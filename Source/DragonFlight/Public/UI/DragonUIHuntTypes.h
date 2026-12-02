#pragma once

#include "CoreMinimal.h"

/**
 * The hunt's view-models (SYS_UI §6, §14.4; ROADMAP M2 hunt HUD). Filled once per frame by
 * FDragonHudHuntModel::Build (DragonHudHunt.h) from UDragonHuntSubsystem and the pawn's
 * UDragonRestraintComponent, or by FDragonUIFakeHunt under -UiFake. The modules read only these.
 *
 * INTEGRATOR EDIT (IMPL_M2 §10 U1): DragonUITypes.h's M1C placeholder `struct FUiHuntView {...}` is
 * deleted and replaced by `#include "UI/DragonUIHuntTypes.h"` at the same place; FUiHudFrame::Hunt keeps
 * its name. The M1C fields (bRoused, AlarmLeftS, Exposure, bInLight, HeardBearingsDeg) are kept here.
 * This header must not include DragonUITypes.h (it is included BY it).
 *
 * Positions are LOCAL HUD units (1080 on the short side), as every other module.
 */

/** Mark shapes (SYS_UI §6.1). Shape carries the meaning; colour only reinforces it. */
enum class EUiHuntMark : uint8
{
	Faint,          // calm, on foot within 60 m: a 6 px dot
	Suspicious,     // eye outline, iris filling bottom-up with awareness (Amber)
	Searching,      // half-lidded eye + a sweeping arc above it (Amber, 0.8 Hz)
	Alert,          // open eye with 6 spikes (Madder): pops 1.25 -> 1, pulses 2 Hz
	WindingUp,      // the alert eye + a line toward the dragon, flashing 2 Hz then 6 Hz in the last 0.4 s of the wind-up
	Down,           // closed eye with 3 small diamonds circling (Mist, 0.5 Hz breathe): knocked, unhurt
	Count
};

struct DRAGONFLIGHT_API FUiHuntMark
{
	uint32 Id = 0;                      // person index + 1 (stable while he lives in the camp)
	EUiHuntMark Shape = EUiHuntMark::Suspicious;
	FVector2D ScreenPos = FVector2D::ZeroVector;
	bool bOnScreen = false;
	float SizePx = 22.f;                // 24 px at <= 50 m .. 14 px at >= 200 m (playtest round 2: 40 px eyes hid the men)
	float Aware01 = 0.f;
	float DistanceM = 0.f;
	bool bOccluded = false;             // no LOS: 35 % alpha
	float WindUp01 = 0.f;               // WindingUp: 0..1 through the 0.8 s swing
	FVector2D LineTo = FVector2D::ZeroVector;   // WindingUp: the dragon's screen point (or the edge)
	FVector2D StemFrom = FVector2D::ZeroVector; // his head on screen: the eye floats StemPx above it on a stem
	int32 Count = 1;                    // marks within 28 px merged into one eye (the most urgent shape) with a count
};

/** An off-screen or behind hunter on the threat ring (SYS_UI §6.2). */
struct DRAGONFLIGHT_API FUiThreatArc
{
	float AngleRad = 0.f;               // screen-space bearing from the centre, 0 = up, clockwise
	float Aware01 = 0.f;                // length 8 + 22 deg * aware; alpha 0.4 + 0.6 aware
	bool bAlert = false;                // Madder, else Amber
	int32 Count = 1;                    // merged within 12 deg
};

enum class EUiIncomingKind : uint8 { Net, ThrowNet, Count };

/** A net coming at him (SYS_UI §6.3): chevron on the ring with a closing TTI ring 48 -> 12 px. */
struct DRAGONFLIGHT_API FUiIncoming
{
	uint32 Id = 0;
	EUiIncomingKind Kind = EUiIncomingKind::Net;
	float AngleRad = 0.f;               // on the ring (screen bearing of the projectile)
	bool bOnScreen = false;
	FVector2D ScreenPos = FVector2D::ZeroVector;
	FVector2D LeadTo = FVector2D::ZeroVector;   // on-screen: the 0.4 s lead hairline's end
	float Tti = 2.5f;                   // shown when <= 2.5 s; flashes under 0.4 s
	bool bWindingUp = false;            // not thrown yet: the chevron shows from the first moment of the swing (hollow)
	bool bTtiRead = true;               // M6a gear-read: the time-to-impact ring only once he has read that gear (Saga)
};

enum class EUiAttach : uint8 { WingL, WingR, Body, Legs, Head, Count };

/** A restraint on the little dragon silhouette (bottom right, next to the condition cluster). */
struct DRAGONFLIGHT_API FUiRestraintGlyph
{
	EUiAttach Where = EUiAttach::WingL;
	uint8 Kind = 0;                     // DragonCore::Hunt::RestraintKind as int
	float Integrity01 = 1.f;            // drains as he wrenches or bites
	float Bite01 = 0.f;
};

/** A chip round the pinned ring (SYS_UI §6.6: "Thrash", "Spark down to burn", "Bite"). */
struct DRAGONFLIGHT_API FUiStruggleChip
{
	FText Label;                        // hunt.csv
	FName Action;                       // glyph (FDragonActions name), NAME_None = none
	float Cooldown01 = 0.f;
	bool bReady = true;
};

/** SYS_UI §6.6. */
struct DRAGONFLIGHT_API FUiStruggleView
{
	enum class EMode : uint8 { None, Snared, Pinned, LastStruggle, Rock };
	EMode Mode = EMode::None;
	float Ring01 = 0.f;                 // Snared: snare time left; Pinned: Bind; LastStruggle/Rock: progress
	int32 Knots = 3;
	int32 KnotsLeft = 3;
	int8 ExpectNext = 0;                // -1 left / +1 right: glows Ember at the reversal moment
	float BeatPhase01 = 0.f;            // LastStruggle / Rock: the chant
	bool bHeaveNow = false;             // inside the +-0.15 s window
	int32 Successes = 0;
	int32 Needed = 3;
	TArray<FUiStruggleChip> Chips;
	bool bHoldAssist = false;           // accessibility: the chip reads "Hold" instead of the alternation
};

enum class EUiHuntStage : uint8 { None, Shadow, Pin, Close, Bind, Secure, Fallback, Count };

/** Everything the hunt HUD draws this frame. */
struct DRAGONFLIGHT_API FUiHuntView
{
	// --- kept from M1C ------------------------------------------------------------------------------
	bool bRoused = false;
	float AlarmLeftS = 0.f;
	float Exposure = 0.f;               // SYS_UI §6.4: < 0.15 closed, < 0.45 lidded, < 0.8 open, else rays
	bool bInLight = false;              // the flame tick
	TArray<float> HeardBearingsDeg;

	// --- M2 -------------------------------------------------------------------------------------------
	bool bActive = false;               // a hunt exists in this world (else every hunt module is idle)
	bool bNearPeople = false;           // HUD context NearPeople (< 600 m of a person)
	bool bHunted = false;               // context Hunted (an encounter, or anyone Alert)
	bool bBound = false;                // context Bound (Bind > 0, snared, pinned)
	bool bCaptive = false;              // the Captive context: only prompts, subtitles, struggle, marks, exposure
	bool bShowExposure = false;         // near people, or on foot within 600 m of a person
	EUiHuntStage Stage = EUiHuntStage::None;
	TArray<FUiHuntMark> Marks;          // <= 24, nearest first
	TArray<FUiThreatArc> Arcs;          // <= 8
	TArray<FUiIncoming> Incoming;       // <= 6
	TArray<FUiRestraintGlyph> Restraints;
	float Bind01 = 0.f;
	FUiStruggleView Struggle;
	FText CaptiveObjective;             // "Throw your weight at the ford" (one line, captivity)
	float CaptiveStep01 = 0.f;
	bool bFirstIncoming = false;        // the very first net ever at him: the one slow-motion tutorial (SYS_UI §6.3)
};
