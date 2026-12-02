#pragma once

#include "CoreMinimal.h"
#include "UI/DragonUITypes.h"

class UWorld;

/**
 * Every player setting of SYS_UI §4.2, in one struct (IMPL_M1C §6). The Settings page edits it,
 * the HUD and style read it, FDragonSettingsApply pushes the engine-side ones.
 *
 * Storage: GGameUserSettingsIni, section [/Script/DragonFlight.DragonUISettings], one key per
 * field (human-editable, like the existing DragonControls/DragonGraphics sections). Settings that
 * already have a home keep it and are only MIRRORED here, read and written through their owners:
 *   mouse sensitivity, invert Y      -> ADragonPlayerController::Get/SetMouseScale, Get/SetInvertY
 *   render resolution                -> ADragonPlayerController::RenderRes
 *   quality preset, fullscreen, vsync, frame limit -> UGameUserSettings
 *   tail fin                         -> UDragonWebRigComponent::SaveFinStyle (Journey ▸ Dragon page)
 *
 * Some rows have no consumer before later milestones (difficulty, guidance, struggle, aim assist,
 * vision cones...). They are real settings: stored, shown, and read by those systems when they
 * land. IMPL_M1C §6.2 lists which apply now.
 */

enum class EDragonDifficulty : uint8 { Gentle, Watchful, Relentless, Custom };
enum class EDragonGuidance : uint8 { Marked, Told };
enum class EDragonStruggle : uint8 { Alternate, HoldAssist, Auto };
enum class EDragonAimAssist : uint8 { Off, Light, Strong };
/** MphMetres is the old mix (MPH, altitude in metres). (M3 round 2) Metric (km/h, metres) is the default: "0 MPH" beside metres read as a mistake. */
enum class EDragonUnits : uint8 { MphMetres, Metric, Imperial };
enum class EDragonReticle : uint8 { AimOnly, Always, Dot };
enum class EDragonUltrawide : uint8 { FullWidth, Clamp16x9 };
enum class EDragonFrameLimit : uint8 { AutoPacer, Fps30, Fps60, Fps120, Off };
enum class EDragonDynRange : uint8 { Wide, Night };
enum class EDragonColourBlind : uint8 { Off, Protan, Deutan, Tritan };
enum class EDragonSubtitleSize : uint8 { S, M, L, XL };
enum class EDragonAmbientSubs : uint8 { Off, NearOnly, All };
enum class EDragonPromptStyle : uint8 { Auto, Keyboard, Xbox, PlayStation };
enum class EHudElementRule : uint8 { Auto, Always, Never };

/** Which groups a change touched (FDragonUISettings::OnChanged's mask). */
enum class EDragonSettingsGroup : uint32
{
	None = 0,
	Gameplay = 1 << 0,
	Hud = 1 << 1,
	Display = 1 << 2,
	Audio = 1 << 3,
	Controls = 1 << 4,
	Access = 1 << 5,
	Data = 1 << 6,
	Style = 1 << 7,     // text scale, colour-blind, high contrast, reduce motion: fonts and tokens rebuild
	All = 0xFF
};
ENUM_CLASS_FLAGS(EDragonSettingsGroup);

struct DRAGONFLIGHT_API FDragonUISettings
{
	// --- Gameplay -------------------------------------------------------------------------------
	EDragonDifficulty Difficulty = EDragonDifficulty::Watchful;
	float HuntSight = 1.f, HuntAim = 1.f, HuntGrip = 1.f, HuntPursuit = 1.f;   // Custom, 0.5-1.5
	EDragonGuidance Guidance = EDragonGuidance::Marked;
	EDragonStruggle Struggle = EDragonStruggle::Alternate;
	bool bLandingAssist = true;
	EDragonAimAssist AimAssist = EDragonAimAssist::Light;
	float CamTrailDelayS = 0.7f;        // 0.3-3
	float CamDistance = 1.f;            // 0.7-1.4
	EDragonUnits Units = EDragonUnits::Metric;
	bool bClock24 = true;

	// --- HUD ------------------------------------------------------------------------------------
	EDragonHudMode HudMode = EDragonHudMode::Contextual;
	EHudElementRule ElementRules[(int32)EHudElement::Count] = {};
	bool bMinimap = false;
	uint8 ChartStyle = 0;               // EDragonChartStyle: 0 Ink (Mór's chart, Q13), 1 Eagle (M3)
	bool bVisionCones = true;
	EDragonReticle Reticle = EDragonReticle::AimOnly;
	float UiScale = 1.f;                // 0.8-1.5 (UUserInterfaceSettings::ApplicationScale)
	float SafeArea = 1.f;               // 0.85-1.0
	EDragonUltrawide Ultrawide = EDragonUltrawide::FullWidth;
	/** F6 (HudCycle) and the old "Show the flight display" toggle: the whole HUD on or off. */
	bool bShowHud = true;

	// --- Display (mirrors; see the header comment) ----------------------------------------------
	float FieldOfView = 90.f;           // 70-110 (consumer: M2 camera pass)
	float MotionBlur = 0.5f;
	float CameraShake = 1.f;
	bool bFilmGrain = false;
	EDragonFrameLimit FrameLimit = EDragonFrameLimit::AutoPacer;
	float BrightnessEV = 0.f;           // -1..+1
	bool bBrightnessCalibrated = false;

	// --- Audio ----------------------------------------------------------------------------------
	float VolMaster = 1.f, VolMusic = 1.f, VolEffects = 1.f, VolWorld = 1.f, VolVoices = 1.f, VolUI = 0.8f;
	EDragonDynRange DynRange = EDragonDynRange::Wide;
	bool bMono = false;
	bool bSoundCaptions = false;

	// --- Controls -------------------------------------------------------------------------------
	bool bInvertYPad = false;
	float StickInner = 0.10f;           // today's radial dead zone (ADragonPawn::ShapeStick); SYS_UI suggests 0.12
	float StickOuter = 0.98f;
	float TakeoffTrigger = 0.6f;
	float DoubleTapS = 0.32f;
	bool bToggleLand = false, bToggleAim = false, bToggleSprint = false, bToggleInteract = false;
	float Vibration = 1.f;
	EDragonPromptStyle PromptStyle = EDragonPromptStyle::Auto;
	bool bConfirmCircle = false;        // swap A/B (Cross/Circle) for menus
	bool bPadClimbOnR2 = true;          // ADragonPawn::bPadClimbInvert
	bool bSouthpaw = false;             // swap sticks

	// --- Accessibility --------------------------------------------------------------------------
	bool bSubtitles = true;
	EDragonSubtitleSize SubtitleSize = EDragonSubtitleSize::M;
	float SubtitleBackground = 0.55f;
	bool bSpeakerNames = true;
	bool bSpeakerColours = true;
	bool bSubtitleDirection = true;
	EDragonAmbientSubs AmbientSubs = EDragonAmbientSubs::NearOnly;
	EDragonColourBlind ColourBlind = EDragonColourBlind::Off;
	bool bHighContrast = false;
	bool bReduceMotion = false;
	bool bReduceFlashes = false;
	bool bHoldToToggleAll = false;
	float SnareSlowTime = 0.f;          // 0 (Off) or 0.5
	float TextScale = 1.f;              // 0.8-1.5

	// --- Data & privacy -------------------------------------------------------------------------
	/** Shipping only: dev builds keep F8 and crash reports as they are today (IMPL_M1C §6.2). */
	bool bCrashReports = false;
	bool bF8Reports = false;

	// --- First-run flags ------------------------------------------------------------------------
	int32 FlightsStarted = 0;           // the first-run "[Esc] Journey  [Tab] Chart" tutorial prompt shows for the first 3

	// --- access ---------------------------------------------------------------------------------
	static const FDragonUISettings& Get();
	/**
	 * Changes settings and persists them: Edit(Group, [](FDragonUISettings& S){ S.TextScale = 1.2f; }).
	 * Clamps every value, saves the ini, applies (style invalidation and FDragonSettingsApply), then
	 * broadcasts OnChanged(Group).
	 */
	static void Edit(EDragonSettingsGroup Group, TFunctionRef<void(FDragonUISettings&)> Change);
	/** Loads from the ini (and the mirrored owners). Called once by UDragonUISubsystem::Initialize. */
	static void Load();
	static void Save();
	/** Back to SYS_UI's defaults for a group (the "Reset all" of a category). */
	static void ResetGroup(EDragonSettingsGroup Group);
	/** The defaults (for "changed" chips next to rows). */
	static const FDragonUISettings& Defaults();

	DECLARE_MULTICAST_DELEGATE_OneParam(FOnChanged, EDragonSettingsGroup /*Groups*/);
	static FOnChanged& OnChanged();

	/** Clamps every field into its documented range. */
	void Sanitize();
	EHudElementRule Rule(EHudElement E) const { return ElementRules[(int32)E]; }
	float HuntMultiplier(int32 Index) const;   // 0 sight, 1 aim, 2 grip, 3 pursuit; preset values unless Custom
};

/**
 * The engine side of the settings (implemented with the Settings page, package P7). Called by
 * FDragonUISettings::Edit and once after Load. Only what can apply in M1C does anything:
 * quality, render resolution, fullscreen, frame limit (the pacer stays when AutoPacer), vsync,
 * motion blur (r.MotionBlur.Amount), brightness (camera auto-exposure bias), master volume
 * (FAudioDevice transient primary volume), UI volume (DragonUISfx), mouse sensitivity and invert
 * (through ADragonPlayerController), pad climb trigger (ADragonPawn::bPadClimbInvert), UI scale
 * (UUserInterfaceSettings::ApplicationScale).
 */
struct DRAGONFLIGHT_API FDragonSettingsApply
{
	static void Apply(const FDragonUISettings& S, EDragonSettingsGroup Groups, UWorld* World);
};
