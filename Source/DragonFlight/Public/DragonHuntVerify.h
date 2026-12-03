#pragma once

#include "CoreMinimal.h"
#include "UObject/Object.h"
#include "Tickable.h"
#include "DragonHuntTypes.h"
#include "DragonHuntVerify.generated.h"

struct FDragonFlightInput;
class FDragonFlightModel;
class UWorld;

/**
 * Unattended verification for M2 (Docs/Design/IMPL_M2.md §8). Nothing here runs unless its flag is on.
 *
 *   -HuntSelfTest              the 40-case perception table (Data/Hunt/perception_cases.json vs
 *                              perception_expected.json, 1e-4), the flight parity golden, the Core rule
 *                              smoke checks, the safety self-checks; logs "[HuntTest] ... PASS|FAIL" and quits
 *   -HuntSelfTest -FlightGoldenWrite   (re)writes Saved/FlightGolden.txt instead of comparing
 *   -HuntAutoplay[=capture|struggle]   the scripted encounter (FDragonHuntAutopilot below); -HuntAutoplayLoops=N
 *                              repeats it (the 10-minute safety soak); quits with "[HuntAuto] PASS|FAIL ..."
 *   -HuntTelemetry             (UDragonHuntSubsystem) the 2 Hz [Hunt] line
 *   -AutoShot -AutoShotOnly=hunt_  the hunt_* gallery (DragonHuntShots)
 *   -Bench                     adds the HuntCamp leg (DragonHuntBench)
 */

/**
 * THE PARITY GOLDEN (ROADMAP M2: "Saved/FlightGolden.txt, 600 frames with zero restraint ... identical").
 * FDragonFlightModel is driven for Frames fixed steps of Dt by Script (no world, no pawn, no restraint:
 * a default FDragonFlightInput), from PosM (0, 0, 300) and CamYaw 0. Every frame writes one line of the
 * state in C99 hex floats (%a), so equality is bit equality:
 *   "f=<n> x=<a> y=<a> z=<a> h=<a> as=<a> act=<a> cv=<a> roll=<a> pitch=<a> path=<a> mode=<d> knife=<a> snared=<a> rolldir=<d>"
 * and a last line "fnv=<hex64>" over all of them. Compare reports the first differing line.
 *
 * The script visits every branch the M2 edit sits beside: cruise; turning; trim climb; a knife edge; a
 * double-tap barrel roll; burst then a turbo double-tap; a committed zoom to a stall and the dive out; a drop;
 * Snare(4) at frame 420 with alternating turns (wrench crossings); strafe; an align request; idle.
 *   0-59 W | 60-119 W + A | 120-179 W + Space | 180-183 E tap, 184-189 none, 190-219 E held (knife)
 *   220-223 Q tap, 224-227 none, 228-231 Q tap (roll) | 232-299 F (burst), 300-303 F tap, 304-307 none,
 *   308-339 F held (turbo) | 340-343 Space tap, 344-347 none, 348-400 Space held (zoom -> stall -> dive)
 *   401-419 none | 420 Snare(4); 420-479 Turn = +1/-1 every 6 frames | 480-509 X (strafe right)
 *   510 align request (CamYaw 1.0) | 511-539 C held (sink/drop) | 540-599 none
 * Write the golden BEFORE the flight-model edit (IMPL_M2 §8.2 step 1); compare after.
 */
namespace DragonFlightGolden
{
	constexpr int32 Frames = 600;
	constexpr float Dt = 1.f / 60.f;
	DRAGONFLIGHT_API FString DefaultPath();                       // Saved/FlightGolden.txt
	/** Fills In for frame F; bSnareNow: call Model.Snare(4) before this frame's Update. */
	DRAGONFLIGHT_API void Script(int32 F, FDragonFlightInput& In, bool& bSnareNow);
	/** Runs the script, returns the golden text (Frames lines + the fnv line). */
	DRAGONFLIGHT_API FString Run();
	DRAGONFLIGHT_API bool Write(const FString& Path);
	/** True when identical; OutFirstDiff: "line 421: expected ... got ...". */
	DRAGONFLIGHT_API bool Compare(const FString& Path, FString& OutFirstDiff);
}

/**
 * The scripted "autopilot encounter" (-HuntAutoplay) that flies the whole M2 loop for unattended
 * verification. It drives the pawn through ADragonPawn::SetScript (the same scripted-input hook the
 * photo director uses) and calls only public game APIs (the same ones a player's keys reach):
 *
 *   1 Setup      11:00, Fair; dragon 600 m south of the camp, AGL 60, facing it, 35 m/s; camp reset
 *   2 Approach   fly at the camp, sinking to AGL 30 over its edge (steer by heading error)
 *   3 Spark      at 140 m, aim and fire one spark at the net rack while a crew man stands 2 m from it:
 *                expects the MERCY FUSE (air-burst >= 3 m from him), knockdowns 45-75 s, no ensure
 *   4 Netted     hold a slow hover-pass over the camp (no rolls) until a hand net drapes (Bind > 0), then
 *                Land (R) inside the camp
 *   5 Pinned     on the ground: no biting, no burning; wait for throw-nets until the capture clock runs
 *   6 Struggle   (=capture, the default) miss every heave -> Captured; (=struggle) hit every heave -> ThrewOff,
 *                then take off and fly away (ends at step 9)
 *   7 Taken      wait for the Taken card; press Break Free (UDragonCaptivity::ChooseBreakFree)
 *   8 Cart       ride; in the ford, wrench on every heave until the cart tips; wrench the hood; hold
 *                Interact on the hobble and the jesses
 *   9 Escape     take off (Space), climb to AGL 120 heading away; wait for Fallback "Away" and Done
 *  10 Verdict    PASS if every step completed in its time limit, ensures == 0, no person ever left
 *                [45, 75] s knocked, and nobody was ever shoved over a > 2.2 m drop; else FAIL with the step
 *
 * Variants (-HuntAutoplay=<v>, playtest round 2: the counterplay and the night route were never flown):
 *   capture   the above; in the cart he works the hood off while the escorts' backs are turned
 *   struggle  wins every heave of the last struggle (throw-off), then flies away
 *   night     as capture, but leaves the cart alone at the ford: the night route (hood, pin, slip out)
 *   evade     no spark; slow passes over the camp, a barrel roll on every chevron (Tti <= 0.55 s):
 *             FAIL if more than 10 % of the nets thrown at him catch (after >= 8 throws)
 *   defend    no spark; netted in a pass, he lands in the camp and burns (else bites) every net within
 *             0.5 s of it landing for 20 s, then takes off: FAIL if the last struggle ever starts
 *   rate      no spark; 70 s hovering over the camp edge (drifting at 5 m/s) then 70 s of straight passes at 45 m/s, AGL 25, shedding
 *             by a roll after each hit; logs "[HuntAuto] rate hover=h/n pass=h/n" (targets: hover 55-70 %,
 *             pass < 25 %, Watchful); PASS on safety alone
 * Setup flags: -HuntAutoplayHour=<0-24> (11), -HuntAutoplayWeather=<clear|fair|overcast|rain|storm|fog> (fair),
 * -HuntAutoplayAgl=<m> (60; the approach sinks to half of it over the camp).
 * Each step logs "[HuntAuto] step=<n> <name> t=<s> bind=<b> stage=<s> ..." and has a time limit (whole run
 * < 600 s game time, inside DF_MAXSEC 900). -HuntAutoplayQuit quits after the verdict (default on).
 */
class DRAGONFLIGHT_API FDragonHuntAutopilot
{
public:
	enum class EStep : uint8 { Setup, Approach, Spark, Netted, Pinned, Struggle, Taken, Cart, Escape, Dodge, Verdict, Done };
	enum class EVariant : uint8 { Capture, Struggle, Night, Evade, Defend, Rate };
	static EVariant ParseVariant(const FString& Name);
	static const TCHAR* VariantName(EVariant V);

	void Start(UWorld* World, EVariant Variant);
	void Tick(UWorld* World, float Dt);
	bool IsDone() const { return Step == EStep::Done; }
	bool Passed() const { return bPassed; }
	const FString& GetFailure() const { return Failure; }
	static const TCHAR* StepName(EStep S);

private:
	void Enter(EStep S);
	void Fail(const FString& Why);
	void SteerTo(UWorld* World, const FVector& TargetM, float WantAgl, float WantSpeed);

	EStep Step = EStep::Setup;
	EVariant Variant = EVariant::Capture;
	float StepT = 0.f;
	float TotalT = 0.f;
	bool bPassed = false;
	FString Failure;
	int32 Loop = 0;
	int32 Loops = 1;
	FVector CampM = FVector::ZeroVector;
	int32 LastBeatCross = 0;
};

/** One hunt_* AutoShot (the photo director copies these fields into its FShot; integrator edit). */
struct DRAGONFLIGHT_API FDragonHuntShotSpec
{
	FString Name;                       // "hunt_camp_day"
	float Hours = 11.f;
	uint8 Weather = 1;                  // EDragonWeather (Fair)
	bool bChase = false;                // the player's chase camera at PoseM (else the fixed camera below)
	FVector CamM = FVector::ZeroVector; // fixed camera (m)
	FRotator CamRot = FRotator::ZeroRotator;
	float CamFov = 55.f;
	FVector PoseM = FVector::ZeroVector;
	float PoseYawDeg = 0.f;
	bool bPoseGround = false;
	float PoseSpeed = 0.f;
	bool bPanel = false;                // capture with the Slate HUD (hunt_hud_threats)
	FName StageId;                      // what DragonHuntShots::Stage sets up
	float SettleS = 6.f;
};

/** M6b's shots (DragonHuntShotsM6b.cpp; IMPL_M6 §18): Ketill at night, the stick-chart, the falcon, the frames, the beacon chain, the knarr. */
namespace DragonHuntShotsM6b
{
	DRAGONFLIGHT_API bool IsM6b(FName Stage);
	DRAGONFLIGHT_API void Plan(UWorld* World, TArray<FDragonHuntShotSpec>& Out);
	DRAGONFLIGHT_API bool Stage(UWorld* World, const FDragonHuntShotSpec& Spec);
	DRAGONFLIGHT_API bool Hold(UWorld* World, const FDragonHuntShotSpec& Spec, float SinceS);
	DRAGONFLIGHT_API void Finish(UWorld* World);
}

/** M8a's shots (DragonHuntShotsM8.cpp; IMPL_M8 §8): the cliff in the storm, Kolbeinn's rope, the heather fire, the fowlers on their ropes. */
namespace DragonHuntShotsM8
{
	DRAGONFLIGHT_API bool IsM8(FName Stage);
	DRAGONFLIGHT_API void Plan(UWorld* World, TArray<FDragonHuntShotSpec>& Out);
	DRAGONFLIGHT_API bool Stage(UWorld* World, const FDragonHuntShotSpec& Spec);
	DRAGONFLIGHT_API bool Hold(UWorld* World, const FDragonHuntShotSpec& Spec, float SinceS);
	DRAGONFLIGHT_API void Finish(UWorld* World);
}

/**
 * The hunt gallery (ROADMAP M2 acceptance): hunt_camp_day, hunt_camp_night, hunt_alert, hunt_net_bloom,
 * hunt_net_drape, hunt_knockdown, hunt_capture, hunt_cart_wake, hunt_hud_threats. Each shot FREEZES the
 * hunt after staging (UDragonHuntSubsystem::SetFrozen, nets and lights too) so the people hold their poses;
 * frames still differ by the usual run-to-run noise (judge with Tools/imgdiff.py). ui_hud_{near,hunted,
 * snared,pinned} are -UiFake scenes in FDragonUIShots (DragonHudHunt.h: FDragonUIFakeHunt).
 */
namespace DragonHuntShots
{
	DRAGONFLIGHT_API void Plan(UWorld* World, TArray<FDragonHuntShotSpec>& Out);
	/** Called once when the shot is framed (after the pose): resets the camp and stages StageId; freezes. */
	DRAGONFLIGHT_API void Stage(UWorld* World, const FDragonHuntShotSpec& Spec);
	/** Called every frame while the shot settles (keeps a staged net in place, the struggle letterbox). */
	DRAGONFLIGHT_API void Hold(UWorld* World, const FDragonHuntShotSpec& Spec, float SinceS);
	/** After the shutter: unfreeze, reset the camp, release the pawn. */
	DRAGONFLIGHT_API void Finish(UWorld* World);
}

/** M6a's hunt shots (DragonHuntShotsM6.cpp; IMPL_M6 §8): planned after the M2 gallery; Stage/Hold return true for theirs. */
namespace DragonHuntShotsM6
{
	DRAGONFLIGHT_API bool IsM6(FName Stage);
	DRAGONFLIGHT_API void Plan(UWorld* World, TArray<FDragonHuntShotSpec>& Out);
	DRAGONFLIGHT_API bool Stage(UWorld* World, const FDragonHuntShotSpec& Spec);
	DRAGONFLIGHT_API bool Hold(UWorld* World, const FDragonHuntShotSpec& Spec, float SinceS);
	DRAGONFLIGHT_API void Finish(UWorld* World);
}

/**
 * The Bench "hunt_camp" leg (ROADMAP M2: hunt GT <= 1.8 ms). The leg hovers 40 m over the camp at 13:00
 * with the lag plus 32 bench crowd records all Alert (UDragonHuntSubsystem::SpawnBenchCrowd), nets
 * flying (the scheduler runs as in play; the restraint component is told to refuse hits so the dragon
 * keeps hovering). Bench.txt gets "hunt_camp ... huntGT avg=… p99=… max=… budget=1.80 PASS|FAIL".
 */
namespace DragonHuntBench
{
	/** The leg's place: camp centre (m), heading, AGL, hour. False when there is no camp (-NoHunt). */
	DRAGONFLIGHT_API bool GetLeg(UWorld* World, FVector& OutPosM, float& OutYawDeg, float& OutAglM, float& OutHours);
	DRAGONFLIGHT_API void BeginLeg(UWorld* World);
	DRAGONFLIGHT_API void SampleFrame(UWorld* World);
	DRAGONFLIGHT_API FString EndLeg(UWorld* World);
}

/**
 * Drives -HuntSelfTest and -HuntAutoplay. Created by ADragonGameMode::StartPlay when either flag is on
 * (integrator edit; held in a UPROPERTY on the game mode). Ticks on game time; the self test waits 3 s
 * for the world (heightmap, scatter masks) then runs once.
 */
UCLASS(Transient)
class DRAGONFLIGHT_API UDragonHuntVerify : public UObject, public FTickableGameObject
{
	GENERATED_BODY()

public:
	static bool IsRequested();
	void Start(UWorld* InWorld);

	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual bool IsTickable() const override { return World.IsValid(); }
	virtual bool IsTickableWhenPaused() const override { return true; }   // the Taken card pauses
	virtual UWorld* GetTickableGameObjectWorld() const override { return World.Get(); }

	/** -HuntSelfTest body: returns PASS/FAIL and fills the report (also logged line by line). */
	static bool RunSelfTest(UWorld* InWorld, FString& OutReport);

private:
	TWeakObjectPtr<UWorld> World;
	bool bSelfTest = false;
	bool bSelfTestDone = false;
	float Since = 0.f;
	TUniquePtr<FDragonHuntAutopilot> Autopilot;
	bool bQuitWhenDone = true;
};
