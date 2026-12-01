#pragma once

#include "CoreMinimal.h"
#include "Subsystems/LocalPlayerSubsystem.h"
#include "Tickable.h"
#include "UI/DragonUITypes.h"
#include "DragonUISubsystem.generated.h"

class SDragonUIRoot;
class SDragonScreen;
class SDragonHudLayer;
class SWidget;
class ADragonPlayerController;
class UGameViewportClient;
class FDragonHudModelBuilder;
class FDragonInputPreprocessor;
class FDragonNavConfig;
class FDragonUINavTest;
struct FDragonUIShotSpec;
enum class EDragonAction : uint8;

/**
 * The interface's owner (SYS_UI §2.1, §14.3; IMPL_M1C §3). One per local player; survives the
 * world (the game never travels between levels: the title screen lives in the Archipelago map).
 *
 * It owns:
 *  - the root widget (SDragonUIRoot) in the game viewport at Z 10, with its layers: HUD, scrim and
 *    blur, the screen stack, modal, veil, debug notice, software pointer;
 *  - the SCREEN STACK: Push / Pop / Replace / ResetTo, a modal on its own layer, the veil on its own
 *    layer. Only the top screen is hit-testable and focusable; covered screens stay alive (their
 *    focus is remembered and restored); popped and replaced screens play their exit animation
 *    (Motion::Screen, 420 ms) before they are removed;
 *  - the PAUSE RULE: the top screen's EDragonScreenPause decides (front-end screens never pause:
 *    the title flyover keeps flying); shot mode never pauses;
 *  - INPUT MODE: flying = ADragonPlayerController::CapturePointer (game only, the Mac cursor park);
 *    a screen up = ReleasePointer (keeps the Retina fixes) then FInputModeUIOnly focused on the
 *    screen's initial widget; the system cursor hides while the last device is a pad;
 *  - the per-frame HUD VIEW-MODEL (FUiHudFrame), built on the game thread in Tick by
 *    FDragonHudModelBuilder, or by FDragonUIFake under -UiFake;
 *  - the input preprocessor, nav config and pointer bridge (registered in Initialize, removed in
 *    Deinitialize);
 *  - flight-time global keys (TickFlightKeys, called from ADragonPlayerController::PlayerTick);
 *  - AutoShot UI shots (ApplyShot), -UiNavTest, the `UI:` perf line, Tune.json hot reload.
 *
 * -LegacyHud (the C22 Canvas fallback) keeps all of this off: IsSlateUI() is false, nothing is
 * added to the viewport and ADragonHUD runs exactly as before.
 *
 * Ticks while paused (FTickableGameObject, IsTickableWhenPaused) on real time.
 */
UCLASS()
class DRAGONFLIGHT_API UDragonUISubsystem : public ULocalPlayerSubsystem, public FTickableGameObject
{
	GENERATED_BODY()

public:
	/** The first local player's UI (nullptr in editor preview worlds, commandlets, -LegacyHud). */
	static UDragonUISubsystem* Get(const UObject* WorldContext);
	/** False under -LegacyHud (or df.ui.Legacy 1 at start-up): the canvas HUD and menus run instead. */
	static bool IsSlateUI();

	UDragonUISubsystem();
	/** Defined in the .cpp: TUniquePtr members hold types only forward-declared here (UHT's generated code must not destroy them). */
	virtual ~UDragonUISubsystem() override;

	virtual void Initialize(FSubsystemCollectionBase& Collection) override;
	virtual void Deinitialize() override;

	/** ADragonGameMode::StartPlay (last line): attach the root, then FDragonUIFlow::Begin (boot -> title, or straight to flight). */
	void OnWorldStarted(UWorld* World);

	// --- screen stack ---------------------------------------------------------------------------
	/** Pushes a screen on top. Pushing the screen already on top updates its args instead (OnActivated again). */
	void Push(EDragonScreen Screen, const FDragonScreenArgs& Args = FDragonScreenArgs());
	/** Pops the top screen (no-op when flying). */
	void Pop();
	/** Pops down to (not including) the first entry of Screen; everything above it closes. */
	void PopTo(EDragonScreen Screen);
	/** Replaces the top screen (title -> main menu, hub -> slots...). */
	void Replace(EDragonScreen Screen, const FDragonScreenArgs& Args = FDragonScreenArgs());
	/** Clears the stack and opens Screen (None = fly). */
	void ResetTo(EDragonScreen Screen, const FDragonScreenArgs& Args = FDragonScreenArgs());
	/** Opens the hub at a tab (and sub-page), or switches tab when the hub is already up. */
	void OpenHub(EDragonHubTab Tab, FName Page = NAME_None);

	EDragonScreen GetTop() const;
	bool IsOpen(EDragonScreen Screen) const;
	bool IsFlying() const { return GetTop() == EDragonScreen::None && !IsVeiled() && !IsModalOpen(); }
	const TArray<FDragonScreenEntry>& GetStack() const { return Stack; }
	/**
	 * Bumped by every stack change and every modal shown. The veil compares it around its Work: a
	 * failed load that rebuilds the main menu it started from (and puts a modal over it) leaves the
	 * top screen's enum unchanged, but the Work still owns what is up and the veil must keep it.
	 */
	uint32 GetChangeSerial() const { return ChangeSerial; }
	TSharedPtr<SDragonScreen> GetTopWidget() const;

	DECLARE_MULTICAST_DELEGATE_TwoParams(FOnStackChanged, EDragonScreen /*Old top*/, EDragonScreen /*New top*/);
	FOnStackChanged OnStackChanged;

	// --- modal ----------------------------------------------------------------------------------
	void ShowModal(const FDragonModalSpec& Spec);
	/** Closes the modal; its OnChoice runs with Choice (-1 = cancelled). */
	void CloseModal(int32 Choice, bool bChecked = false);
	bool IsModalOpen() const;

	// --- veil -----------------------------------------------------------------------------------
	/** Runs a veil (SYS_UI §3.2). A second call while one runs is queued after it. */
	void RunVeil(FDragonVeilJob Job);
	bool IsVeiled() const;
	/** Called by SDragonVeil when its fade-out ended. */
	void OnVeilFinished();
	/** AutoShot only: removes the veil (and the queue) now, without its After screen or OnDone. */
	void AbortVeil();

	// --- HUD ------------------------------------------------------------------------------------
	const FUiHudFrame& GetHudFrame() const { return Frame; }
	/** Glance (Left Alt / Y tap): every element for 4 s. */
	void Glance();
	/** F6: Contextual -> Full -> Minimal -> Off -> Contextual (saved). */
	void CycleHudMode();
	/** A toast from the UI itself (not the story): "Saved", discovery. Duplicates merge. */
	void ShowToast(FName Kind, const FText& Line1, const FText& Line2, float Seconds = 4.f);
	TSharedPtr<SDragonHudLayer> GetHudLayer() const;

	// --- flight-time keys -----------------------------------------------------------------------
	/**
	 * ADragonPlayerController::PlayerTick calls this every frame instead of its old key block (Slate
	 * UI only). While flying: Pause -> hub Journey (Esc does not open the hub during a cutscene: it
	 * belongs to the skip), Chart -> hub Chart, Saga (Saga mode), SkyTime (Open Skies), ControlsRef,
	 * HudCycle, Glance. Screens handle their own keys through Slate (SDragonUIRoot::OnPreviewKeyDown).
	 */
	void TickFlightKeys(ADragonPlayerController* PC);
	/** ADragonPlayerController: the app lost focus while flying (SYS_UI §2.1: only from None, never on the title). */
	void OnFocusLost();

	// --- the legacy int Screen shim -------------------------------------------------------------
	/**
	 * ADragonPlayerController::SetScreen forwards here: 0 -> None, 1 -> Hub (MenuPage 0 Settings,
	 * 1 Journey ▸ Sky & Time, 2 Settings ▸ Controls), 2 -> Hub Chart. bPause false = shot mode
	 * (the photo director's 23_* shots).
	 */
	void SetLegacyScreen(int32 Screen, int32 MenuPage, bool bPause);
	/**
	 * What the controller's int Screen mirror reads: 0 when no screen that wants the pointer is up
	 * (flying, Boot, Title stage A, a veil over flight), 2 when the hub shows Chart, else 1. The
	 * controller's existing rules key off it unchanged: Screen != 0 keeps the free system cursor
	 * (Retina fixes), Screen == 0 parks it; bPanelOpen (= Screen != 0) stops mouse look and fire.
	 */
	int32 GetLegacyScreen() const;

	// --- focus ----------------------------------------------------------------------------------
	/**
	 * The widget keyboard/pad focus belongs on now: the modal's, else the top screen's remembered or
	 * initial focus; nullptr while flying. ADragonPlayerController::ReleasePointer focuses it (UIOnly
	 * input mode) instead of the old GameAndUI mode. Tick runs a FOCUS GUARD: while a screen is up,
	 * if user focus is null or outside the root (a click on the bare viewport, a settings change that
	 * re-created the viewport), it is put back here (logged under -UiTrace).
	 */
	TSharedPtr<SWidget> GetFocusTarget() const;

	// --- input device ---------------------------------------------------------------------------
	EUiInputDevice GetDevice() const;
	EUiInputDevice GetGlyphDevice() const;
	EUiPadFamily GetPadFamily() const;

	// --- AutoShot -------------------------------------------------------------------------------
	/** Shot mode on: no pausing, no attract timeout, animations run to their end before IsShotReady. */
	void SetShotMode(bool bOn);
	bool IsShotMode() const { return bShotMode; }
	/** True when no screen, page or HUD animation is still running (the shutter waits for it). */
	bool IsSettled() const;
	/** The root painted within the last 2 frames (window capture would include Slate). */
	bool WasRootPaintedRecently() const;
	TSharedPtr<SDragonUIRoot> GetRoot() const { return Root; }

	// --- FTickableGameObject --------------------------------------------------------------------
	virtual void Tick(float DeltaTime) override;
	virtual TStatId GetStatId() const override;
	virtual ETickableTickType GetTickableTickType() const override { return ETickableTickType::Conditional; }
	virtual bool IsTickable() const override;
	virtual bool IsTickableWhenPaused() const override { return true; }
	virtual UWorld* GetTickableGameObjectWorld() const override;

private:
	void EnsureRoot();
	void RemoveRoot();
	void ApplyTopState();               // focus, input mode, pause, mirrors after any stack change
	void ApplyPause();
	void ApplyInputMode();
	TSharedPtr<SDragonScreen> MakeScreen(EDragonScreen Screen, const FDragonScreenArgs& Args);
	void BeginExit(const TSharedPtr<SDragonScreen>& Widget);
	void TickExits();
	void BuildFrame(float RealDt);
	void TickPerf(float RealDt);
	void NotifyStackChanged(EDragonScreen OldTop);
	ADragonPlayerController* GetPC() const;
	UWorld* GetGameWorld() const;

	TSharedPtr<SDragonUIRoot> Root;
	TSharedPtr<SDragonHudLayer> HudLayer;
	TArray<FDragonScreenEntry> Stack;
	TArray<TSharedPtr<SDragonScreen>> Exiting;      // playing their exit animation
	TSharedPtr<SWidget> ModalWidget;
	TFunction<void(int32, bool)> ModalChoice;
	TSharedPtr<SWidget> VeilWidget;
	TArray<FDragonVeilJob> VeilQueue;

	FUiHudFrame Frame;
	TSharedPtr<FDragonHudModelBuilder> Builder;   // shared, not unique: UHT's vtable ctor would need the complete type
	TArray<FUiToastView> UiToasts;
	uint32 NextToastId = 1;

	TSharedPtr<FDragonInputPreprocessor> Preprocessor;
	TSharedPtr<FDragonNavConfig> NavConfig;
	TSharedPtr<FDragonUINavTest> NavTest;

	TWeakObjectPtr<UWorld> BoundWorld;
	double LastTickTime = 0.0;
	double LastTuneCheck = 0.0;
	bool bShotMode = false;
	bool bGlanceRequested = false;
	bool bPausedByUI = false;
	int32 LegacyPage = 0;

	// perf (the `UI:` line every 10 s, beside the controller's `Perf:` line)
	double PerfAcc = 0.0;
	double HudPaintMsSum = 0.0;
	double HudPaintMsMax = 0.0;
	int32 HudPaintFrames = 0;
	int32 HudElementsMax = 0;
	friend class SDragonHudLayer;
	void ReportHudPaint(double Ms, int32 Elements);

	// --- implementation state (DragonUISubsystem.cpp) -------------------------------------------
	void StartVeil(FDragonVeilJob Job);
	void FinishVeil();
	void TickFocusGuard();
	void TickCover();
	void TickToasts(float RealDt);
	void TickNavTest(float RealDt, double Now);
	void SyncLegacy(bool bForce);
	void TraceFocus(const TSharedPtr<SWidget>& Focused, const TCHAR* Why);
	friend struct FDragonUIConsole;

	/** Initialize ran with the Slate UI on (false under -LegacyHud, in commandlets, without Slate). */
	bool bActive = false;
	/** Widgets taken off a layer while Slate may still be painting them; dropped at the next tick. */
	TArray<TSharedPtr<SWidget>> Retired;
	TWeakObjectPtr<UGameViewportClient> AttachedViewport;
	TOptional<FDragonModalSpec> PendingModal;
	FName ModalId;
	bool bVeilFinishPending = false;
	/** The legacy shim's bPause == false (the photo director's 23_* shots): this stack never pauses. */
	bool bLegacyNoPause = false;
	int32 LastSyncedScreen = -1;
	int32 LastSyncedPage = -1;
	double WorldStartedAt = 0.0;
	TOptional<EUiInputDevice> DeviceOverride;     // DF.UiDevice
	TWeakPtr<SWidget> LastTracedFocus;            // -UiTrace
	bool bPhotoLogged = false;
	uint32 ChangeSerial = 0;
	/** The app lost focus while a veil into flight ran: the hub opens when the veil hands over (SYS_UI §2.1). */
	bool bFocusLostInVeil = false;
};
