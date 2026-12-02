#pragma once

#include "CoreMinimal.h"
#include "DragonHuntTypes.h"

/**
 * Procedural poses for the silhouette people (ROADMAP M2: "procedural poses from the hunters.js table";
 * SYS_Hunters §9.3's clip list is the contract the M7 art replaces). Pure functions + a small smoothed
 * state per person; no UObject, no asset. DragonPersonAnim.cpp.
 *
 * THE JOINTS (local, right-handed UE, a man facing +X): Root (feet; yaw, fall pitch, sit drop), Pelvis
 * (0, 0, 0.95), Chest (0, 0, 1.30), Head (0, 0, 1.62), ShoulderL/R (0, -/+0.22, 1.45), HipL/R
 * (0, -/+0.10, 0.92), ElbowL/R (0.30 m down the upper arm), HandL/R (0.32 m down the forearm). Arms and legs
 * hang down at rest; a positive Pitch swings them FORWARD (web rx negative = forward, so Pitch = -rx); a
 * positive ElbowBend folds the forearm forward and up (playtest round 2: the rigid arm read as a zombie's;
 * bracing on a rope is elbows bent, hands at the chest).
 *
 * THE WEB TABLE (hunters.js draw(), kept; rx in the web's sign):
 *   walk swing  s = sin(walk) * (1 - sit); legs rx +-0.55 s; arms rx -+0.35 s
 *   sit         legs rx -1.45 sit (ground seat) / -1.1 (bench); body drops 0.78 (ground) / 0.42 (bench)
 *   arm_l       torch -1.05 (rz 0.1); alert -0.9; haul/stoop -1.0; eat -0.55; work -0.5
 *   arm_r       alert & thrower -1.9 (arm up to throw); work -1.45 + 0.75 sin(7.5 t) (hammering);
 *               tend -0.8 + 0.35 sin(1.6 t); eat -0.7 - max(0, sin(1.1 t)); chat -0.35 + 0.35 sin(2.3 t) max(0, sin(0.4 t));
 *               haul/stoop -1.0
 *   lean        stoop 0.55, work 0.12 (rate 4/s); sit rate 3/s; KO fall rate 3/s, recovery 2/s
 *
 * M2 ADDITIONS:
 *   WindUp   right arm circles overhead: pitch 2.4, roll 0.9 sin(2 pi * 1.25 t) (the net whirls at 1.25 Hz),
 *            left arm forward 0.6 (the pole's fork); body twists 0.3 away from the target
 *   Throw    right arm sweeps from 2.4 to -0.4 over 0.25 s, chest pitches 0.3 forward, step forward
 *   Cast     both arms out wide (roll +-1.3) then forward and down over 0.5 s
 *   HornBlow left hand to the mouth (pitch 2.2, roll 0.5), head tilted back 0.25, chest swells
 *   Point    left arm straight at the dragon (aimed by LookDirLocal), mouth-open head bob 2 Hz
 *   Brace / CartHaul  lean back 0.35, both arms forward 1.2, short steps on the 0.9 s chant beat
 *   Lying    the knock sequence (rounds 1-2: planks, then a corpse with an arm up): 0-3 s sprawled on
 *            his back, arms out; from 4 s, every 4-8 s (his own rhythm) a 2.4 s BEAT - a hand to the head
 *            (elbow bent), a knee drawn up, or a roll onto the left elbow - with a groan. Spine twist <= 25 deg,
 *            shoulder raise <= 100 deg, head roll <= 20 deg. Flat again for the last 1.4 s (the get-up
 *            starts from flat). BREATHING: chest 1 + 0.08 sin(2 pi 0.28 t) with a shoulder lift (the
 *            chest pitch rides the breath): heaving, readable at 40 m; never still, never limp
 *            (STORY_BIBLE §2.1). A sprawl (bSprawl) is the first phase only.
 *   GetUp    2.2 s: sit up (0-0.8 s), roll to a knee (0.8-1.6), stand with a 0.3 rad sway that fades over
 *            4 s (groggy), one hand to the head
 *   Stagger  1.5-3 s: lean back 0.3, arms out, two stumbling steps, head shake
 *   Cower    crouch 0.4, arms over the head
 *   Sleep    not drawn (inside the lean-to)
 */
struct DRAGONFLIGHT_API FDragonPersonPose
{
	// Root (applied to the actor): feet offset, yaw is the record's.
	FVector RootOffsetM = FVector::ZeroVector;
	float RootPitch = 0.f;          // -pi/2: flat on his back
	float RootRoll = 0.f;
	// Joint rotations (radians, local; see the header comment for signs).
	float PelvisYaw = 0.f;
	float ChestPitch = 0.f;         // + forward lean
	float ChestYaw = 0.f;
	float ChestScale = 1.f;         // breathing
	float HeadPitch = 0.f;
	float HeadYaw = 0.f;
	float HeadRoll = 0.f;
	float ArmPitch[2] = { 0.f, 0.f };   // 0 = left, 1 = right; + forward
	float ArmRoll[2] = { 0.f, 0.f };    // + outward
	float ElbowBend[2] = { 0.15f, 0.15f };   // the forearm's bend at the elbow, + forward (0 straight; a relaxed arm hangs a little bent)
	float PropLean = 0.f;           // the right-hand prop leaned back over the shoulder (rad): the pole carried slanted
	float LegPitch[2] = { 0.f, 0.f };   // + forward
	float KneeBend[2] = { 0.f, 0.f };   // the lower leg's extra bend (sit, kneel)
	/** The right-hand prop's swing (the fleyg-net pole circles in WindUp). */
	float PropSpin = 0.f;
	bool bPropOut = true;           // the prop shows (a thrown net leaves the hand)
};

/** Per-frame input, built from the record (ADragonPerson::UpdateFromRecord). */
struct DRAGONFLIGHT_API FPersonAnimInput
{
	EHuntAct Act = EHuntAct::Walk;
	EHuntState State = EHuntState::Calm;
	EHuntRole Role = EHuntRole::Crew;
	bool bMoving = false;
	float Speed = 0.f;              // m/s
	bool bTorch = false;
	bool bGroundSeat = true;
	bool bSitting = false;          // eat/sit at a seat and not moving
	float WindUp = 0.f;             // seconds into the wind-up (0 = none)
	float ThrowT = -1.f;            // seconds since release (< 0 = none)
	float HornT = 0.f;              // seconds left blowing
	float KnockLeft = 0.f;          // > 0: lying
	float KnockT = 0.f;             // seconds since he went down (the knock sequence's clock)
	bool bSprawl = false;           // thrown by a heave (a few seconds), not knocked by a spark (a minute)
	float GetUpLeft = 0.f;          // > 0: getting up
	float StaggerLeft = 0.f;
	float Phase = 0.f;              // personal (web man.phase)
	double Time = 0.0;              // hunt clock
	FVector LookDirLocal = FVector::ForwardVector;   // toward the dragon / POI in the body frame (head and point aim)
	// IMPL_People2: what the skeletal body needs beyond the procedural pose
	FVector VelM = FVector::ZeroVector;   // the record's velocity (world, m/s)
	uint32 Seed = 0;                      // the record's seed (idle start times, stagger and fidget choice)
	uint8 Duty = 0;                       // EHuntDuty (a throw-netter on Approach creeps and pre-rolls his cast)
	float DragonDistM = 1e6f;             // to the dragon (the cast's lead-in within 18 m)
	float KnockTotal = 0.f;               // the knock's whole length (the knock-down schedule)
};

/** Smoothed per person (web: walk, sit, lean, koT). */
struct DRAGONFLIGHT_API FDragonPersonAnimState
{
	float Walk = 0.f;               // stride phase (rad)
	float Sit = 0.f;                // 0..1
	float Lean = 0.f;
	float Ko = 0.f;                 // 0 standing .. 1 flat
	float Grog = 0.f;               // post-get-up sway, fades over 4 s
	float BreathPhase = 0.f;
};

namespace DragonPersonAnim
{
	/** Advances the smoothed state (rates from the web table). */
	DRAGONFLIGHT_API void Step(FDragonPersonAnimState& S, const FPersonAnimInput& In, float Dt);
	/** The pose for this frame. */
	DRAGONFLIGHT_API void Evaluate(const FDragonPersonAnimState& S, const FPersonAnimInput& In, FDragonPersonPose& Out);
	/** The knock-down's beat in progress (its index, for the groan on its start), or -1. */
	DRAGONFLIGHT_API int32 LyingBeat(const FPersonAnimInput& In);
	/** SYS_Hunters §9.3 clip name an M7 skeletal body would play for this input ("walk", "net_windup", "lie_breathe"). */
	DRAGONFLIGHT_API FName ClipFor(const FPersonAnimInput& In);
}
