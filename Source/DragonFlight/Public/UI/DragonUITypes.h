#pragma once

#include "CoreMinimal.h"
#include "Templates/Function.h"
#include "DragonStoryTypes.h"
#include "DragonPrompts.h"
#include "DragonDialogue.h"
#include "DragonMarkers.h"
#include "DragonSaveGame.h"
#include "UI/DragonUIHuntTypes.h"   // FUiHuntView (M2; UHT wants every include before .generated.h)
#include "UI/DragonUIMinimapTypes.h"   // FUiMinimapView (M3)
#include "DragonUITypes.generated.h"

class SDragonScreen;
class SWidget;

/**
 * Shared vocabulary of the M1C interface (Docs/Design/IMPL_M1C.md, SYS_UI §2.1 and §14.4).
 *
 * Two halves:
 *  - the screen stack's names (EDragonScreen, EDragonHubTab, FDragonScreenArgs, FDragonModalSpec);
 *  - the view-models the HUD and the screens read. The UI never calls into the pawn, the story or
 *    the save system while painting: FDragonHudModelBuilder (UI/Hud/DragonHudModel.h) fills an
 *    FUiHudFrame once per frame on the game thread, and FDragonUIData (UI/DragonUIData.h) builds the
 *    front-end rows. Under -UiFake, FDragonUIFake fills the same structs instead.
 *
 * Units: positions on screen are LOCAL Slate units of the viewport, which the DPI curve makes
 * 1080-reference pixels on the short side (Config/DefaultEngine.ini UIScaleCurve). World positions
 * are METRES on UE axes, as everywhere in the story and save code.
 */

/** Every screen the stack can hold (SYS_UI §2.1). None = flying, the HUD only. */
UENUM()
enum class EDragonScreen : uint8
{
	None,
	Boot,       // in-game boot veil (the same widget the MoviePlayer shows)
	Title,      // stage A: press any key
	MainMenu,   // stage B
	NewSaga,
	Slots,      // load (or save, FDragonScreenArgs::SlotsMode)
	Chapters,
	Credits,
	Settings,   // the Settings page as a standalone screen (from the main menu)
	Hub,        // tabbed pause hub (EDragonHubTab)
	Photo,      // reserved (photo mode, P6 of SYS_UI): no widget in M1C
	Taken,      // capture card (stub in M1C)
	Veil,       // in-game loading: hosted on its own layer, never on the stack
	Modal       // hosted on the modal layer, never on the stack
};

/** Hub tabs, in display order (ROADMAP C31: Hoard after Saga). */
UENUM()
enum class EDragonHubTab : uint8
{
	Journey,
	Chart,
	Saga,
	Hoard,
	Folk,
	Wildlife,
	Lore,
	Settings,
	Count UMETA(Hidden)
};

/** Settings categories (SYS_UI §4.2). */
enum class EDragonSettingsCategory : uint8
{
	Gameplay,
	Hud,
	Display,
	Audio,
	Controls,
	Accessibility,
	Data,
	Count
};

/** The material registers (SYS_UI §1.2): decides scrim, blur and panel language. */
enum class EDragonRegister : uint8
{
	Sky,        // no panels: the HUD
	Hall,       // smoked glass over a blurred, dimmed world
	Codex       // vellum leaves
};

/** Whether a screen pauses the game while it is on top (front-end screens keep the flyover alive). */
enum class EDragonScreenPause : uint8
{
	Pause,
	NoPause,
	Inherit     // as the screen under it (a modal over the hub pauses; over the title it does not)
};

/** Slots screen mode. */
enum class EDragonSlotsMode : uint8
{
	Load,
	Save,       // manual save from Journey: pick one of 5 manual slots
	NewSaga     // New Saga's step 4 when sagas 1-3 are all used: pick one to overwrite
};

/** UI sounds (SYS_UI §1.6; Deny and Step added for refused actions and slider steps). */
enum class EUiSfx : uint8
{
	Focus,
	Accept,
	Back,
	Tab,
	MapOpen,
	Toast,
	Discovery,
	Saved,
	Deny,
	Step,
	Count
};

/** The device that drives glyphs and the cursor rule (SYS_UI §12.3). */
enum class EUiInputDevice : uint8
{
	KeyboardMouse,
	Gamepad
};

enum class EUiPadFamily : uint8
{
	Xbox,           // also the fallback for unknown pads
	PlayStation
};

/** HUD mode (SYS_UI §5.2). Same order as DragonCore::Hud::Mode. */
enum class EDragonHudMode : uint8
{
	Contextual,
	Full,
	Minimal,
	Off
};

/** Same order as DragonCore::Hud::Element. */
enum class EHudElement : uint8
{
	Compass,
	Region,
	Clock,
	Objective,
	Instruments,
	Condition,
	Prompts,
	Toasts,
	Subtitles,
	Reticle,
	Stamina,
	Markers,
	Count
};

/** Injury glyphs (SYS_UI §6.5). M1C: only -UiFake produces them. */
enum class EUiInjury : uint8
{
	TornMembrane,
	Bruised,
	Dazed,
	Soaked
};

/** -UiFake HUD scenarios (DragonUIFake.h). */
enum class EUiFakeScene : uint8
{
	None,           // real data
	Calm,           // calm cruise: almost nothing
	Objective,      // a fresh objective with distance, compass ring and an on-screen marker
	Prompt,         // a hold prompt filling, and a blocked secondary prompt
	Toasts,         // three toasts, one merged x2, the saving knot
	Subtitles,      // two lines and a speaker card
	Cutscene,       // letterbox, subtitles, skip ring at 60 %
	Aim,            // reticle with 4 of 6 charges, recharge filling
	Ground,         // standing: gait name, no speed numerals
	Hurt,           // vigour 42 % with the ghost bar, bind 3/10, two injuries
	Arrival,        // the region banner mid-hold
	Everything,     // every module at once (layout stress at 150 % text)
	Near,           // M2: walking near the camp, suspicious marks
	Hunted,         // M2: the Pin stage, nets incoming
	Snared,         // M2: a hand net on a wing, the rope ring
	Pinned,         // M2: grounded under nets, the bind ring
	Captive         // M2: in the cart, the chant's beat
};

// ------------------------------------------------------------------------------------------------
// Screen stack
// ------------------------------------------------------------------------------------------------

/** What a screen is opened with. One struct for all screens keeps the stack API small. */
struct DRAGONFLIGHT_API FDragonScreenArgs
{
	/** Hub: the tab to open on. */
	EDragonHubTab Tab = EDragonHubTab::Journey;
	/** A sub-page inside a tab or screen: Hub/Journey "skytime", "dragon"; Settings "controls", "brightness". */
	FName Page;
	/** Slots/Continue: the saga (1-3); 0 = the most recent one. */
	int32 Saga = 0;
	EDragonSlotsMode SlotsMode = EDragonSlotsMode::Load;
	/** NewSaga: the step to open on (1-4); AutoShot uses it. */
	int32 Step = 1;
	/** Opened from the front end (so Back returns to the main menu, and Quit items are hidden). */
	bool bFromFrontEnd = false;
	/** Settings: the category to open on. */
	EDragonSettingsCategory Category = EDragonSettingsCategory::Gameplay;
};

/** One live entry on the stack. */
struct DRAGONFLIGHT_API FDragonScreenEntry
{
	EDragonScreen Screen = EDragonScreen::None;
	FDragonScreenArgs Args;
	TSharedPtr<SDragonScreen> Widget;
	/** The widget that had focus when this screen was covered; restored when it is uncovered. */
	TWeakPtr<SWidget> LastFocus;
};

/** One button of a modal. */
struct DRAGONFLIGHT_API FDragonModalOption
{
	FText Label;
	/** Destructive: must be held 0.8 s (SYS_UI §11.1). */
	bool bHoldToConfirm = false;
	/** Focused when the modal opens. */
	bool bDefault = false;
};

/** A modal question (SYS_UI §11.1). Choice index -1 = cancelled (Back). */
struct DRAGONFLIGHT_API FDragonModalSpec
{
	FName Id;                                   // for logs and -UiNavTest
	FText Title;
	FText Body;
	TArray<FDragonModalOption> Options;
	/** Optional checkbox under the body ("Always send"); its state is passed to OnChoice. */
	FText CheckLabel;
	bool bCheckDefault = false;
	TFunction<void(int32 /*Choice*/, bool /*bChecked*/)> OnChoice;
};

/** A veil run (SYS_UI §3.2): fade to Night, work, wait for the world, show the region, fade out. */
struct DRAGONFLIGHT_API FDragonVeilJob
{
	/** Runs once the screen is fully dark (teleport, apply a save, start a chapter). Game thread. */
	TFunction<void(UWorld*)> Work;
	/** After the fade-out: the screen to show (None = fly). */
	EDragonScreen After = EDragonScreen::None;
	FDragonScreenArgs AfterArgs;
	/** Shown over the dark while waiting (Banner style); empty = the region the dragon is in. */
	FText Heading;
	bool bShowRegion = true;
	/** Wait for the scatter and shaders to settle (FDragonUIFlow::IsWorldSettled). */
	bool bWaitForWorld = true;
	float MinSeconds = 0.8f;
	float MaxSeconds = 20.f;
	/** Called after the fade-out finished (or immediately if the veil could not run). */
	TFunction<void()> OnDone;
};

/** One entry of the per-screen action bar (SYS_UI §4: "[A] Select  [B] Resume"). */
struct DRAGONFLIGHT_API FDragonActionBarItem
{
	/** EDragonAction as uint8 (keeps this header free of DragonInput.h). */
	uint8 Action = 0;
	FText Label;
	bool bEnabled = true;
	/** Shown as "hold" (a ring around the glyph). */
	bool bHold = false;
};

// ------------------------------------------------------------------------------------------------
// HUD view-models (filled once per frame; SYS_UI §14.4)
// ------------------------------------------------------------------------------------------------

/** Instruments, reticle and stamina (from ADragonPawn). */
struct DRAGONFLIGHT_API FUiFlightView
{
	bool bValid = false;                // a dragon exists
	float SpeedMS = 0.f;
	FText ModeName;                     // ADragonPawn::GetModeName (GLIDE, FLAT OUT, WALK...)
	bool bFlatOut = false;              // burst or turbo: the speed numerals tint Ember
	float AltitudeM = 0.f;
	float AglM = 0.f;
	int32 Shots = 6;                    // spark charges
	int32 MaxShots = 6;
	float ShotRecharge01 = 0.f;         // progress of the next charge (0 when full)
	bool bAiming = false;
	bool bGrounded = false;
	bool bSwimming = false;
	bool bLanding = false;              // on the landing approach
	float HeadingDeg = 0.f;             // compass degrees, 0 = north
	float Stamina01 = 1.f;              // the arc: the lower of the knife-edge/roll charge and M4's Wind (C5)
	bool bKnifeOrRoll = false;
	bool bModeChanged = false;          // the mode name changed this frame
	/** The pawn's legacy health (0..100); becomes Weariness/Strain in M2. */
	float Health = 100.f;
};

/** Where he is (top left) and the arrival banner. */
struct DRAGONFLIGHT_API FUiRegionView
{
	FName IslandId;                     // FDragonIds (isle_vardey); None over open sea far from land
	FText Name;                         // display name, never a World.json name
	FText Gloss;                        // "the beacon isle"
	bool bOver = false;                 // over the island (else nearest, DistanceKm away)
	float DistanceKm = 0.f;
	/** Saga mode: what this island calls him (STORY_BIBLE §3.1, by Regard tier); empty otherwise. */
	FText Tell;
	/** Changes when a new arrival banner should play (first visit, or a repeat after 10 min). */
	uint32 ArrivalSerial = 0;
	bool bArrivalFirstVisit = false;
};

/** Clock, weather, wind (top right). */
struct DRAGONFLIGHT_API FUiClockView
{
	float Hours = 12.f;
	FText Weather;                      // "Fair"
	int64 Day = 0;                      // saga day (0 in free flight: not shown)
	bool bSaga = false;
	float WindFromDeg = 0.f;            // compass bearing the wind blows from
	float WindMS = 0.f;
};

/** The story's objective plus what the HUD computes about it. */
struct DRAGONFLIGHT_API FUiObjectiveView
{
	FDragonObjective Objective;         // copy (UI never holds a pointer into story code)
	float DistanceM = -1.f;             // horizontal, -1 when no target
	float BearingDeg = 0.f;
	float DeltaHeightM = 0.f;           // target minus dragon: the caret above 80 m
	bool bTold = false;                 // Guidance = Told: directions, never distances
};

/** A world marker after projection (SYS_UI §5.5). */
struct DRAGONFLIGHT_API FUiMarkerView
{
	FName Id;
	EDragonMarkerKind Kind = EDragonMarkerKind::Story;
	FText Label;
	FName Icon;
	FVector2D ScreenPos = FVector2D::ZeroVector;   // local units; already pinned to the safe box when off-screen
	bool bOnScreen = false;
	float EdgeAngleRad = 0.f;           // chevron direction when pinned
	float DistanceM = 0.f;
	float BearingDeg = 0.f;
	float CompassOffsetDeg = 0.f;       // for the compass ribbon
	float RadiusPx = 0.f;               // area markers: projected radius
	bool bPrecise = true;
	bool bOccluded = false;             // behind terrain: 35 % and no label
	float Alpha = 1.f;
};

struct DRAGONFLIGHT_API FUiInjury
{
	EUiInjury Kind = EUiInjury::TornMembrane;
	FText Name;
	float Remaining01 = 1.f;
};

/** Bottom-right cluster (SYS_UI §6.5). M1C: vigour mirrors the pawn's health; bind and injuries are -UiFake only. */
struct DRAGONFLIGHT_API FUiConditionView
{
	float Vigour01 = 1.f;
	float VigourGhost01 = 1.f;          // the Madder ghost: holds 0.6 s, drains 40 %/s
	bool bMending = false;
	float Bind01 = 0.f;
	TArray<FUiInjury> Injuries;
	/** M4 (C5): Fed 0..1 and Wet wings 0..1 (UDragonNeedsComponent; 1 and 0 with -NoNeeds). */
	float Fed01 = 1.f;
	float Wet01 = 0.f;
	/** The Fed glyph shows when hungry, or for a few seconds after he ate; the Wet glyph while his wings are wet. */
	bool bShowFed = false;
	bool bShowWet = false;
	bool IsNominal() const { return Vigour01 > 0.99f && Bind01 <= 0.f && Injuries.Num() == 0 && !bShowFed && !bShowWet; }
};

/** The prompt pill (copies of the bus's resolved prompts). */
struct DRAGONFLIGHT_API FUiPromptView
{
	bool bHasPrimary = false;
	FDragonPrompt Primary;
	bool bHasSecondary = false;
	FDragonPrompt Secondary;
	/** Changes whenever the primary's source or text changes (the pill animates in). */
	uint32 Serial = 0;
};

/** One toast on screen (story toasts plus the UI's own). */
struct DRAGONFLIGHT_API FUiToastView
{
	uint32 Id = 0;                      // stable while it lives (for its slide-in)
	FName Kind;                         // "discovery", "saga", "hint", "freed", "condition", "wildlife", "folk", "lore", "hoard"
	FText Line1;
	FText Line2;
	float Age = 0.f;
	float Duration = 4.f;
	int32 Count = 1;
};

/** Subtitles and the speaker card (from UDragonDialogueSubsystem). */
struct DRAGONFLIGHT_API FUiSubtitleView
{
	TArray<FDragonSubtitle> Lines;      // oldest first, at most two
	/** Per line: -1 speaker off-screen left, +1 right, 0 on screen or unknown (the ‹ › chevron). */
	TArray<int8> OffscreenSide;
	bool bHasCard = false;
	FDragonSpeakerCard Card;
};

/** Cutscene furniture (from ADragonSceneDirector). */
struct DRAGONFLIGHT_API FUiCinemaView
{
	bool bScene = false;
	float Letterbox01 = 0.f;
	float Fade01 = 0.f;
	bool bSkipPrompt = false;
	float SkipHold01 = 0.f;
};

// FUiHuntView: UI/DragonUIHuntTypes.h (M2, SYS_UI §6, §14.4).

/** Everything the flight HUD draws this frame. */
struct DRAGONFLIGHT_API FUiHudFrame
{
	bool bValid = false;
	bool bFake = false;                 // filled by -UiFake
	double RealTime = 0.0;              // FPlatformTime seconds (animations run while paused)
	float RealDt = 0.f;
	FVector2D ViewSize = FVector2D(1920.0, 1080.0);   // local units
	bool bSaga = false;

	FUiFlightView Flight;
	FUiRegionView Region;
	FUiClockView Clock;
	FUiObjectiveView Objective;
	TArray<FUiMarkerView> Markers;      // nearest first, budget 16 (SYS_UI §5.5)
	FUiConditionView Condition;
	FUiPromptView Prompts;
	TArray<FUiToastView> Toasts;        // newest last
	FUiSubtitleView Subtitles;
	FUiCinemaView Cinema;
	FUiHuntView Hunt;
	FUiMinimapView Minimap;      // M3 (DragonHudMinimap.h)
	bool bSaving = false;               // the spinning knot
	FText Notice;                       // DragonReport::Notice() ("Report sent")
	bool bGlance = false;               // Glance pressed this frame
};

// ------------------------------------------------------------------------------------------------
// Front-end view-models (FDragonUIData)
// ------------------------------------------------------------------------------------------------

/** One save row on the Slots screen. */
struct DRAGONFLIGHT_API FUiSaveRow
{
	FString Slot;                       // "saga1_auto0"; empty = an empty manual slot (Save mode)
	FDragonSaveHeader Header;           // with the thumbnail JPEG
	FText KindLine;                     // "Latest", "Rest · Mávastakkr", "Auto", "Manual · before the camp"
	FText Place;                        // region display name
	FText When;                         // "2 h ago", "Yesterday", "Sat 14:02"
	bool bLatest = false;
	bool bEmpty = false;
};

/** A saga's summary (Continue's meta lines, the Slots header, Journey's "This saga"). */
struct DRAGONFLIGHT_API FUiSagaSummary
{
	int32 Saga = 0;
	bool bExists = false;
	FString LatestSlot;
	FText ChapterLine;                  // "Chapter III · Straight Lines"
	FText Place;
	FText Meta;                         // "Day 6 · 7 h 12 m played · saved 2 h ago"
	FText Difficulty;                   // "Watchful"
	float CompletionPct = 0.f;
};

enum class EUiChapterState : uint8
{
	Locked,
	Reached,
	Played,
	Done
};

/** A picture-stone card on the Chapters screen (SYS_UI §3.6). */
struct DRAGONFLIGHT_API FUiChapterCard
{
	FName Id;
	int32 Number = 0;
	FText Numeral;                      // "III" ("Prologue" for 0)
	FText Title;
	FText Blurb;                        // empty until reached
	EUiChapterState State = EUiChapterState::Locked;
	FString ArtPath;                    // Content/UI/Chapters/ChNN.jpg when it exists
	FText Counts;                       // "Lore 4/7 · Wildlife 2/5"
};

/** Journey's right column (SYS_UI §4.1). */
struct DRAGONFLIGHT_API FUiJourneyView
{
	bool bSaga = false;
	FText Eyebrow;                      // "CHAPTER III · STRAIGHT LINES"
	FText Line;                         // objective line
	FText Sub;                          // objective sub (prose italic)
	FUiConditionView Condition;
	FText ConditionNote;                // "Torn membrane (left) · heals in 2 h rest"
	FText SagaStats;                    // "Day 6 · 7 h 12 m · charted 38 %"
	FText Counts;                       // "Folk 11 · Wildlife 14/31 · Lore 9/40"
	bool bCanSave = false;
	FText SaveBlockedWhy;               // "You can't save while you're being hunted."
	bool bCanRest = false;              // at a lair (M3)
	bool bOpenSkies = false;            // the Sky & Time item shows
	FText LastSavedAgo;                 // for the quit modals
};

/** A credits section (Content/UI/Credits.json). */
struct DRAGONFLIGHT_API FUiCreditSection
{
	FText Heading;
	TArray<FText> Lines;
};
