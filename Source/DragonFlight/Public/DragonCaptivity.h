#pragma once

#include "CoreMinimal.h"
#include "UObject/Object.h"
#include "DragonHuntTypes.h"
#include "DragonCaptivity.generated.h"

class UDragonHuntSubsystem;
class ADragonCageCart;

/** Where in captivity he is (ROADMAP C12, C13; SYS_Hunters §7; STORY_BIBLE §3.5 "cage cart before Ch VII"). */
enum class ECaptivityPhase : uint8
{
	None,
	Taking,     // fade to black with the sound going on: rope, the chant, the horn's three shorts (2.5 s)
	Card,       // the Taken card is up (SDragonTakenCard; game paused); waits for Break Free
	Waking,     // in the cage, hooded and hobbled: dark, then camp sounds; the cart starts (4 s)
	Riding,     // on the drag-road; the objective line reads "Throw your weight at the ford"
	Ford,       // the cart is in the ford: rock it (wrench on the chant's heave, x4 in a row)
	Tipped,     // in the water, door sprung: shake the hood (wrench), bite the hobble (hold Interact 3 s)
	Night,      // the cart passed the ford untipped and stopped at the road's end: the night route
	Hood,       //   rub the hood off on the bars: hold Interact + alternate turns, 6 crossings, unseen
	Pin,        //   bite the door pin: hold Interact 4 s at the door while the guard looks away
	SlipOut,    //   out and away on foot; bite the hobble at a sharp rock or burn it at a brazier (2 s)
	Free,       // wings free: take off; the lag gives chase (Close/Pin, then Fallback once he is away)
	Done
};

/** The pawn's input while captive (ADragonPawn::TickCaptive feeds it). */
struct DRAGONFLIGHT_API FCaptiveInput
{
	float Turn = 0.f;               // wrench / weight throws (+ left)
	bool bInteractHeld = false;
	bool bClimbPressed = false;     // take off once free
	float Dt = 0.f;
};

/**
 * Capture -> Taken -> wake in the cage cart -> escape (ROADMAP M2 "Last struggle -> Taken -> cage-cart
 * escape"; C12 / C13). A UObject owned by UDragonHuntSubsystem.
 *
 * BeginCapture (the last struggle was lost): saves blocked; the hunt's encounter ends (NoteCaptured);
 * DragonHuntSfx: chant + three shorts; after 2.5 s the UI pushes the Taken card (EDragonScreen::Taken,
 * which pauses). C13: "Break Free" is the default and is always played out; "Return to last rest" only on
 * Gentle (the card does the load itself; captivity is cancelled by the load).
 *
 * ChooseBreakFree (the card's Break Free; integrator edit in SDragonTakenCard.cpp):
 *   - time passes: the sky jumps to dusk, 21:00, when that is 6-14 h on (else WakeSkipHours, 8 h), so a capture
 *     at 11:00 wakes in the gloaming (at 19:00 it was still full day: playtest round 1),
 *     the world-state day rolls if it must;
 *   - the camp's cart is placed on its drag-road WakeBeforeFordM short of the ford, door shut;
 *     the lag becomes its crew (4 Haul, 2 Escort, the rest stay in camp);
 *   - the pawn goes captive (ADragonPawn::SetCaptive(cart)): hood (no spark, the view narrows to a slot),
 *     wing-hobble (WingBind 1 both), jesses; Bind shows but the capture clock is off;
 *   - Waking -> Riding; the cart hauls at 1.3 m/s (~135 s from 175 m short of the ford); the chant's 0.9 s
 *     beat drives the HUD struggle ring. On the road he can rub the hood off on the bars (Interact + alternate
 *     turns, 6 crossings) while no escort is looking at the cage (each looks 3.5 s of every 13 s; the eye over
 *     him fills before he turns); caught at it, the bars are banged (Weariness +10) and the step starts again.
 *     Still hooded at the tip, the hood takes 5 blind crossings in the water, under the casts.
 *
 * THE FORD ROUTE (the default the story bible names first): in the ford's reach, four on-beat weight
 * throws in a row tip the cart (ADragonCageCart::Rock / CanTip; S3: never onto a person); in the water the
 * hood comes off with the tip (it snags on the bars), he bites the hobble (3 s) and the jesses (2 s) -> Free.
 * From 1 s after the tip the throw-net escort wades in to <= 10 m and casts (a 1.4 s swing, its eye and line
 * on the HUD; 4 s between casts): a thrash (alternate turns) during the swing ducks it, else a net lies over
 * him and must be bitten off (1.5 s) before the strap; the bite in progress is lost. The other escort carries
 * a hand fleyg-net: once he is free, the getaway has one telegraphed long throw.
 * If the cart leaves the ford's reach untipped -> Night.
 *
 * THE NIGHT ROUTE (C12 "or slip out at night", the 4 steps of SYS_Hunters §7.3 re-cut as hood -> pin ->
 * slip out -> bite the hobble): the cart stops at the road's end (the shore) and the sky runs to 23:00; one
 * guard by the cart (Duty Guard), the rest asleep. Each step needs the guard not to see him (his ordinary
 * perception; the cage bars give trans 0.5). Seen: the guard bangs the bars (Weariness +20) and that step's
 * progress resets. FAIL-FORWARD: after 2 failures the guard is an owl who dozes (attention x0.3); after 4
 * a squall comes and the pin snaps by itself. It never soft-locks.
 *
 * Free: restraints cleared; ADragonPawn::ReleaseCaptive; the escape is noisy (the lag Alerts, Close/Pin
 * against a fresh dragon is allowed but the capture clock needs 3 standing within 25 m as ever); once he
 * is > 300 m from every person and unseen 14 s the encounter's Fallback sounds "Away" -> Done:
 * consequences (Hunt blob escapes++, lastEscape; world-state flag "hunt_escaped" += 1; an autosave
 * "Escaped", allowed again now), OnEscaped(camp, "ford" | "night") for the story.
 */
UCLASS(Transient)
class DRAGONFLIGHT_API UDragonCaptivity : public UObject
{
	GENERATED_BODY()

public:
	static constexpr float TakingS = 2.5f;
	static constexpr float WakingS = 4.f;
	static constexpr float WakeSkipHours = 8.f;
	static constexpr float BiteHobbleS = 3.f;
	static constexpr float BiteJessesS = 2.f;
	static constexpr int32 HoodCrossings = 6;
	static constexpr float PinBiteS = 4.f;
	static constexpr float StrapBurnS = 2.f;
	static constexpr float AwayM = 300.f;
	static constexpr float AwayUnseenS = 14.f;

	void Init(UDragonHuntSubsystem* InOwner);
	void Tick(float Dt);

	void BeginCapture(int32 Camp, const FVector& AtM);
	/** The Taken card's Break Free (and the autopilot, through the same call). */
	void ChooseBreakFree();
	/** The card loaded a rest save instead (Gentle): drop everything, no consequences. */
	void Cancel();
	/** Drops the escape's waiting "Escaped" autosave (UDragonHuntSubsystem::ResetLive, Deinitialize). */
	static void StopEscapeSave();
	/** Taking or Card: taken, not yet in the cage. Nothing he does moves him (ADragonPawn holds him still). */
	bool IsBeingTaken() const { return Phase == ECaptivityPhase::Taking || Phase == ECaptivityPhase::Card; }
	/** ADragonPawn::TickCaptive, every frame while captive. */
	void CaptiveInput(const FCaptiveInput& In);

	bool IsCaptive() const { return Phase != ECaptivityPhase::None && Phase != ECaptivityPhase::Done && Phase != ECaptivityPhase::Free; }
	bool IsActive() const { return Phase != ECaptivityPhase::None && Phase != ECaptivityPhase::Done; }
	ECaptivityPhase GetPhase() const { return Phase; }
	float GetPhaseTime() const { return PhaseT; }
	/** The one objective line the captivity HUD shows (hunt.csv keys; empty when none). */
	FText GetObjectiveLine() const;
	/** 0..1 progress of the current step (hood crossings, bite, rock streak), for the struggle ring. */
	float GetStepProgress01() const;
	ADragonCageCart* GetCart() const { return Cart.Get(); }
	int32 GetTimesTaken() const { return TimesTaken; }
	int32 GetFailures() const { return Failures; }
	/** The haul chant (0.9 s beat): phase 0..1 and whether Now is inside a heave window (+-0.15 s). */
	float GetBeatPhase01() const;
	bool IsOnBeat() const;
	FName GetEscapeMethod() const { return Method; }
	static const TCHAR* PhaseName(ECaptivityPhase P);
	/** An escort (riding) or the night guard is looking at the cage now: work now and he is seen. */
	bool IsWatched() const { return bWatched; }
	/** Tipped: an escort's cast is winding up at him (0..1 through the swing; 0 when none). Thrash to duck it. */
	float GetIncomingCast01() const;
	/** Nets the escorts have cast over him in the water, not yet bitten off. */
	int32 GetNetsOnHim() const { return NetsOnHim; }

private:
	void SetPhase(ECaptivityPhase P);
	void Wake();
	void Free(FName InMethod);
	void Finish();
	void FailStep();
	bool GuardSeesHim() const;

	UPROPERTY(Transient) TObjectPtr<UDragonHuntSubsystem> Owner;
	TWeakObjectPtr<ADragonCageCart> Cart;
	ECaptivityPhase Phase = ECaptivityPhase::None;
	float PhaseT = 0.f;
	int32 Camp = INDEX_NONE;
	FVector TakenAtM = FVector::ZeroVector;
	int32 TimesTaken = 0;
	int32 Failures = 0;
	float BeatT = 0.f;
	float Progress = 0.f;           // seconds or crossings of the current step
	int32 LastCross = 0;
	float UnseenT = 0.f;
	bool bHobbleOff = false;
	bool bJessesOff = false;
	FName Method;
	float SeenCooldown = 0.f;
	float BanterT = 0.f;            // Riding: seconds to the haulers' next line
	float TippedAtT = -1.f;         // hunt-clock seconds the cart went over (the escorts' grace runs from it)
	float ClockT = 0.f;
	int32 BanterNext = 0;
	// Playtest round 2: the ride was 34 s of waiting. Now it is played: he works the hood off on the bars
	// and bites the jesses while the escorts look away (each looks at the cage for 3.5 s of every 13 s),
	// and in the water the escorts wade in and cast between his bites (1.4 s swing, <= 10 m; thrash to duck).
	bool bWatched = false;
	bool bJessesOffRide = false;    // (kept false: the straps are the water's; the ride is the hood's)
	float RideProgress = 0.f;       // the ride's own step (hood crossings, then the jesses' bite seconds)
	int32 RideSeen = 0;
	int32 Caster = INDEX_NONE;      // the escort swinging a cast now (Tipped)
	float CastT = 0.f;
	float CastCool = 0.f;
	bool bDucked = false;
	int32 NetsOnHim = 0;
	float NetBiteT = 0.f;
	TArray<int32> NetVisuals;       // the cast nets' projectile ids (draped over his back; released as bitten)
	void TickEscortEyes(float Dt);
	void TickEscortCasts(float Dt);
	void SeenOnRide();
	/** The sky's jump while he is out: to dusk (21:00) when that is 6-14 h on, else WakeSkipHours. */
	static float WakeSkipFor(float HoursNow);
};
