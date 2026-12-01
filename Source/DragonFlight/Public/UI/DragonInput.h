#pragma once

#include "CoreMinimal.h"
#include "InputCoreTypes.h"
#include "Framework/Application/IInputProcessor.h"
#include "Framework/Application/NavigationConfig.h"
#include "Core/DragonBindingsCore.h"
#include "UI/DragonUITypes.h"

class APlayerController;
class FSlateApplication;
class ICursor;
class SWidget;

/**
 * Input for M1C (SYS_UI §12, ROADMAP C23/C33): one action table instead of raw key polling.
 *
 *  - FDragonActions: actions -> keys, loaded from Data/Input/bindings.json (the single source:
 *    the game, the Controls page and Tools/Input/validate_bindings.py all read it) plus the
 *    player's overrides in Saved/Input/bindings.user.json. The pawn and the controller ask
 *    Down/Pressed instead of IsInputKeyDown(EKeys::W).
 *  - FDragonInputPreprocessor: device detection (glyphs, cursor rule), the rebind key capture,
 *    and the "this click was real" note the pointer bridge needs.
 *  - FDragonNavConfig: Slate navigation for menus from the menu actions (WASD, arrows, D-pad,
 *    left stick; Accept/Back), with WASD off while a text field has focus.
 *  - FDragonPointerBridge: the Mac fullscreen pointer fix carried into Slate (see its comment).
 *
 * FLIGHT PARITY (the hard rule): the default table reproduces DragonPawn.cpp's GatherInput key lists
 * exactly, and Down/Pressed are the same IsInputKeyDown/WasInputKeyJustPressed calls over those
 * lists, so -Bench and AutoShot 40-44 cannot change. DragonFlight.UI.InputParity (automation) and
 * Tests/Core/test_bindings.cpp check the table against the old lists. If bindings.json is missing or
 * invalid, a built-in copy of the same table is used (logged), so flight never loses its keys.
 */

/** Every action. The order is the Controls page order; ids (EnumToId) are bindings.json's "id". */
enum class EDragonAction : uint8
{
	// --- flight and ground (the pawn; DragonPawn.cpp GatherInput) --------------------------------
	Faster,         // W
	Slower,         // S
	TurnLeft,       // A
	TurnRight,      // D
	Climb,          // Space (also take off: Pressed(Climb))
	Sink,           // Left Ctrl, C, K
	Sprint,         // Shift
	Burst,          // F, J, B / pad A
	StrafeLeft,     // Z, O / pad X
	StrafeRight,    // X, P / pad B
	KnifeLeft,      // Q, L / LB
	KnifeRight,     // E, ; / RB
	Land,           // I, R
	Fire,           // 1, U, LMB / RT (only when climb is not on R2)
	Aim,            // RMB, 2
	FaceCamera,     // G, H / D-pad up
	Recentre,       // V, MMB / D-pad down, RS click
	BoomIn,         // wheel up / D-pad left
	BoomOut,        // wheel down / D-pad right
	CruiseReset,    // LS click

	// --- verbs (ROADMAP C32/C33; consumers arrive in M2+) ----------------------------------------
	Interact,       // R on the ground / Y hold
	Crouch,         // C on foot
	Huff,           // 3
	TailSweep,      // 4
	Sense,          // hold Y
	Glance,         // Left Alt / Y tap: the whole HUD for 4 s

	// --- global (play time) ----------------------------------------------------------------------
	Pause,          // Esc / Menu: the hub at Journey
	Chart,          // Tab, M / View: the hub at Chart
	Saga,           // N: the hub at Saga (Saga mode)
	SkyTime,        // T: Journey ▸ Sky & Time (Open Skies only, ROADMAP C34)
	ControlsRef,    // F1, / : Settings ▸ Controls
	Photo,          // F7 (photo mode: later milestone)
	HudCycle,       // F6
	Report,         // F8 (dev; Shipping only with the setting on)

	// --- dev (compiled out of Shipping; ignored in Saga mode) ------------------------------------
	DevQuality,     // F2
	DevTime,        // F3
	DevWeather,     // F4
	DevRes,         // F5

	// --- menus -----------------------------------------------------------------------------------
	MenuAccept,     // Enter, Space, LMB(click is Slate's) / A
	MenuBack,       // Esc, Backspace, RMB / B
	MenuTabPrev,    // Q / LB
	MenuTabNext,    // E / RB
	MenuSubPrev,    // Z / LT
	MenuSubNext,    // C / RT
	MenuSecondary,  // X / X
	MenuTertiary,   // F / Y
	MenuUp,         // W, Up / D-pad up (left stick through FDragonNavConfig)
	MenuDown,
	MenuLeft,
	MenuRight,

	Count
};

/** Raw analog sources the pawn shapes itself (ShapeStick/ShapeTrigger). */
enum class EDragonAxis : uint8
{
	MoveY,          // Gamepad_LeftY
	TurnX,          // Gamepad_LeftX
	LookX,          // Gamepad_RightX
	LookY,          // Gamepad_RightY
	TriggerR,       // Gamepad_RightTriggerAxis
	TriggerL,       // Gamepad_LeftTriggerAxis
	Count
};

/** Which devices' keys a query looks at (parity: the pawn filters some reads, e.g. no mouse fire while a panel is open). */
enum class EDragonDevices : uint8
{
	Keyboard = 1 << 0,
	Mouse = 1 << 1,
	Pad = 1 << 2,
	KeyboardMouse = Keyboard | Mouse,
	All = Keyboard | Mouse | Pad
};
ENUM_CLASS_FLAGS(EDragonDevices);

/** Binding slots the Controls page edits. */
enum class EDragonBindSlot : uint8
{
	Kbm0,
	Kbm1,
	Kbm2,           // a third keyboard key (parity: Sink has Ctrl, C and K); shown as "also"
	Pad0,
	Pad1
};

/** The live keys of one action. */
struct DRAGONFLIGHT_API FDragonBinding
{
	TArray<FKey, TInlineAllocator<3>> Kbm;
	TArray<FKey, TInlineAllocator<2>> Pad;
};

/** Static facts about an action (from bindings.json). */
struct DRAGONFLIGHT_API FDragonActionInfo
{
	EDragonAction Action = EDragonAction::Count;
	FName Id;
	FName LabelKey;                 // a DragonUI string key ("ui.act.burst")
	FName Group;                    // "flight", "camera", "verbs", "global", "menu", "dev"
	uint32 Contexts = 0;            // DragonCore::Bindings::ContextBits
	bool bRebindable = true;
	bool bProtected = false;
	bool bHold = false;
};

/** Result of a rebind capture. */
enum class EDragonCaptureResult : uint8
{
	Captured,
	Cancelled,      // Esc
	Cleared,        // Backspace
	TimedOut        // 5 s
};

class DRAGONFLIGHT_API FDragonActions
{
public:
	/** The table, loaded on first use (game thread). */
	static FDragonActions& Get();

	/** Defaults (bindings.json; the built-in copy when missing) + user overrides. Logs a summary line "[UI] bindings: 52 actions, 2 overrides". */
	bool Load();
	/** Writes the overrides (only what differs from the defaults) to UserPath(). */
	bool Save() const;
	void ResetAction(EDragonAction Action);
	void ResetAll();

	// --- queries (the same PlayerController calls the pawn made before) --------------------------
	bool Down(const APlayerController* PC, EDragonAction Action, EDragonDevices Devices = EDragonDevices::All) const;
	bool Pressed(const APlayerController* PC, EDragonAction Action, EDragonDevices Devices = EDragonDevices::All) const;
	bool Released(const APlayerController* PC, EDragonAction Action, EDragonDevices Devices = EDragonDevices::All) const;
	/** Raw analog value (PC->GetInputAnalogKeyState), southpaw swap applied. */
	float Axis(const APlayerController* PC, EDragonAxis Axis) const;

	/** Slate side: does this key trigger the action (menus, the root's global keys)? */
	bool Matches(const FKey& Key, EDragonAction Action, EDragonDevices Devices = EDragonDevices::All) const;
	/** The first action in Context bound to Key (menu context for Slate key events). */
	bool FindAction(const FKey& Key, uint32 ContextBits, EDragonAction& OutAction) const;

	// --- table -----------------------------------------------------------------------------------
	const FDragonBinding& Binding(EDragonAction Action) const;
	const FDragonBinding& DefaultBinding(EDragonAction Action) const;
	const FDragonActionInfo& Info(EDragonAction Action) const;
	FText Label(EDragonAction Action) const;
	/** The key glyphs show for this action on a device (first key of that device; invalid when unbound). */
	FKey PrimaryKey(EDragonAction Action, EUiInputDevice Device) const;
	static FName EnumToId(EDragonAction Action);
	static bool IdToEnum(FName Id, EDragonAction& OutAction);

	// --- rebinding -------------------------------------------------------------------------------
	/** The action Key would collide with in an overlapping context (Count when none). */
	EDragonAction ConflictFor(EDragonAction Action, const FKey& Key) const;
	/**
	 * Key is the digital twin of a stick or trigger flight reads raw (L2 beside the sink axis, a
	 * stick direction beside move/turn) and Action is read in flight: a rebind must refuse it, or
	 * every pull of the trigger would also fire the action. Fire's own default R2 is allowed.
	 */
	bool IsFlightAxisKey(EDragonAction Action, const FKey& Key) const;
	/** Sets a slot (the key moves off any other slot of the same action). Does not save. False when not rebindable or the device is wrong. */
	bool Bind(EDragonAction Action, EDragonBindSlot Slot, const FKey& Key);
	/** Clears a slot; refused (false) when it would leave a protected action without a key on that device. */
	bool Clear(EDragonAction Action, EDragonBindSlot Slot);
	/** Swap: Action takes Key, the conflicting action gets Action's old key in that slot (the conflict modal's "Swap"). */
	bool SwapWithConflict(EDragonAction Action, EDragonBindSlot Slot, const FKey& Key);
	FKey KeyInSlot(EDragonAction Action, EDragonBindSlot Slot) const;
	bool IsChanged(EDragonAction Action) const;

	/**
	 * Captures the next key for the Controls page (SYS_UI §12.2): Esc cancels, Backspace clears,
	 * 5 s times out. Keys of devices not in Allowed are ignored (a pad cell waits for a pad key).
	 * Done runs on the game thread. Only one capture at a time (a second Begin cancels the first).
	 */
	void BeginCapture(EDragonDevices Allowed, TFunction<void(EDragonCaptureResult, FKey)> Done, float TimeoutS = 5.f);
	void CancelCapture();
	bool IsCapturing() const;

	/** A readable name for a key for keycaps ("Space", "L Ctrl", "Wheel Up", "LB"). */
	static FText KeyLabel(const FKey& Key);

	/** Broadcast after Load, Bind, Clear, Swap, Reset (glyphs, nav config and the Controls page refresh). */
	FSimpleMulticastDelegate OnBindingsChanged;
	uint32 GetSerial() const { return Serial; }

	/** Data/Input/bindings.json under the project, else Content/InputData/bindings.json (a package). */
	static FString DefaultsPath();
	/** Saved/Input/bindings.user.json. */
	static FString UserPath();

private:
	FDragonActions() = default;
	void Rebuild();                 // Live (Core table) -> Bindings (FKey arrays)
	void LoadBuiltIn();             // the compiled copy of bindings.json
	/** Rebuild, bump the serial, broadcast OnBindingsChanged. */
	void Commit();
	/** Bind's edit without Commit (SwapWithConflict changes two actions, then commits once). */
	bool BindNoCommit(EDragonAction Action, EDragonBindSlot Slot, const FKey& Key);
	/** Ends the capture and runs its callback (the preprocessor and Tick's timeout call this). */
	void FinishCapture(EDragonCaptureResult Result, const FKey& Key);
	/** True if any key of the action on the allowed devices passes Test (the one loop behind Down/Pressed/Released/Matches). */
	template<typename TTest> bool AnyKey(int32 Index, EDragonDevices Devices, TTest&& Test) const;

	DragonCore::Bindings::Table DefaultsTable;
	DragonCore::Bindings::Table Live;
	TArray<FDragonBinding> Bindings;
	TArray<FDragonBinding> DefaultBindings;
	TArray<FDragonActionInfo> Infos;
	TArray<uint32> KbmMouseBits;    // per action: bit i set when Bindings[a].Kbm[i] is a mouse key (precomputed: no string work per query)
	TArray<FText> LiteralLabels;    // per action: a label given as literal text in bindings.json (empty for "@key" labels)
	FKey AxisKeys[(int32)EDragonAxis::Count];
	uint32 Serial = 0;
	bool bLoaded = false;
	bool bBuiltIn = false;          // the defaults came from the compiled copy
	bool bTableBroken = false;      // even the compiled copy failed: every action is unbound
	friend class FDragonInputPreprocessor;
	TFunction<void(EDragonCaptureResult, FKey)> CaptureDone;
	EDragonDevices CaptureAllowed = EDragonDevices::All;
	double CaptureDeadline = 0.0;
};

/**
 * Registered with FSlateApplication::RegisterInputPreProcessor by UDragonUISubsystem (index 0).
 *
 *  - Device detection (SYS_UI §12.3): an analog value above 0.35 or any pad button means Gamepad;
 *    a key, a click or more than 4 px of mouse travel means KeyboardMouse. Switches after 100 ms of
 *    hysteresis and broadcasts OnDeviceChanged. The Button-prompts setting can pin the family.
 *  - Rebind capture: while FDragonActions is capturing, the next key/button (of an allowed device)
 *    is consumed and reported; nothing else sees it.
 *  - Genuine mouse buttons are reported to FDragonPointerBridge (so an injected click is never a
 *    second click).
 *  - While the pointer bridge drives the pointer (a screen is up and its mode is not Off), the left
 *    button, the wheel and movement it relays are consumed when the engine's own reading is the wrong
 *    one (stale position in OsFullscreen; everything in GamePointer), so a press reaches widgets once,
 *    at the right place (FDragonPointerBridge's comment).
 * Never consumes anything else: flight input is untouched (with no screen up the bridge is Off).
 */
class DRAGONFLIGHT_API FDragonInputPreprocessor : public IInputProcessor
{
public:
	static TSharedRef<FDragonInputPreprocessor> Create();
	static FDragonInputPreprocessor* Get();     // the registered instance, or nullptr

	virtual void Tick(const float DeltaTime, FSlateApplication& SlateApp, TSharedRef<ICursor> Cursor) override;
	virtual bool HandleKeyDownEvent(FSlateApplication& SlateApp, const FKeyEvent& InKeyEvent) override;
	virtual bool HandleKeyUpEvent(FSlateApplication& SlateApp, const FKeyEvent& InKeyEvent) override;
	virtual bool HandleAnalogInputEvent(FSlateApplication& SlateApp, const FAnalogInputEvent& InAnalogInputEvent) override;
	virtual bool HandleMouseMoveEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override;
	virtual bool HandleMouseButtonDownEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override;
	virtual bool HandleMouseButtonUpEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override;
	/** A double-click is a press too (SButton presses on it): same capture and bridge rules as a down. */
	virtual bool HandleMouseButtonDoubleClickEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent) override;
	virtual bool HandleMouseWheelOrGestureEvent(FSlateApplication& SlateApp, const FPointerEvent& InWheelEvent, const FPointerEvent* InGestureEvent) override;
	virtual const TCHAR* GetDebugName() const override { return TEXT("DragonInput"); }

	EUiInputDevice GetDevice() const { return Device; }
	/** The pad family glyphs use: the setting when pinned, else detected (Mac GameController product category when available), else Xbox. */
	EUiPadFamily GetPadFamily() const;
	/** The device glyphs should show: the Button-prompts setting when not Auto, else GetDevice(). */
	EUiInputDevice GetGlyphDevice() const;

	DECLARE_MULTICAST_DELEGATE_OneParam(FOnDeviceChanged, EUiInputDevice);
	FOnDeviceChanged OnDeviceChanged;

private:
	void Note(EUiInputDevice Seen);
	bool TryCapture(const FKey& Key);
	/** Pad family from UInputDeviceSubsystem's most recent hardware device (at most once a second). */
	void DetectPadFamily(const FPlatformUserId& User);
	/** The rules shared by button down and double-click. */
	bool HandleButtonDown(const FPointerEvent& MouseEvent);

	EUiInputDevice Device = EUiInputDevice::KeyboardMouse;
	EUiInputDevice Pending = EUiInputDevice::KeyboardMouse;
	double PendingSince = 0.0;
	FVector2D MouseTravel = FVector2D::ZeroVector;
	EUiPadFamily DetectedFamily = EUiPadFamily::Xbox;
	double FamilyCheckedAt = -1.0;
};

/**
 * Menu navigation (SYS_UI §12.4). Installed with FSlateApplication::SetNavigationConfig while the
 * UI subsystem lives; the engine default comes back on shutdown.
 *  - Directions from MenuUp/Down/Left/Right's bindings (arrows, WASD, D-pad) and the left stick
 *    (threshold 0.5); WASD is ignored while an SEditableText has focus.
 *  - Repeat: 0.35 s delay, then every 0.09 s (GetRepeatRateForPressure).
 *  - Accept/Back from MenuAccept/MenuBack, swapped on the pad by the "Confirm button: Circle" setting.
 * Rebuilt on FDragonActions::OnBindingsChanged.
 */
class DRAGONFLIGHT_API FDragonNavConfig : public FNavigationConfig
{
public:
	FDragonNavConfig();
	/** Unhooks from OnBindingsChanged and the settings (the subsystem drops the config on Deinitialize). */
	virtual ~FDragonNavConfig() override;
	void RebuildFromBindings();

	virtual EUINavigation GetNavigationDirectionFromKey(const FKeyEvent& InKeyEvent) const override;
	virtual EUINavigationAction GetNavigationActionFromKey(const FKeyEvent& InKeyEvent) const override;
	// The engine marks this deprecated (4.24) but still calls it from the base FromKey; ours answers
	// the same rules for any caller that uses the old entry point.
	PRAGMA_DISABLE_DEPRECATION_WARNINGS
	virtual EUINavigationAction GetNavigationActionForKey(const FKey& InKey) const override;
	PRAGMA_ENABLE_DEPRECATION_WARNINGS
	virtual float GetRepeatRateForPressure(float InPressure, int32 InRepeats) const override;

public:
	/** True while an editable text has keyboard focus (WASD and the menu letters are text then). */
	static bool IsTextFieldFocused();

private:
	/** OS key repeats of a held direction, held back to 0.35 s then 0.09 s (the analog stick's rate). */
	bool PassRepeat(const FKeyEvent& InKeyEvent) const;

	TSet<FKey> LetterKeys;          // WASD-style keys that must pass through to text fields
	FDelegateHandle BindingsHandle;
	FDelegateHandle SettingsHandle;
	mutable FKey RepeatKey;
	mutable double RepeatLastAt = 0.0;
	mutable int32 RepeatCount = 0;
	mutable uint64 RepeatFrame = 0;    // one decision per key event, however many widgets ask about it
	mutable bool bRepeatPassed = true;
};

/**
 * The Mac fullscreen pointer fix, for Slate (SYS_UI §1.1 risk gate; DragonGameMode.cpp history).
 *
 * The problem it carries over: in a fullscreen window on the mini's Retina display the engine's
 * own cursor position went stale (kept the start-up position, its height pinned to the top), so the
 * canvas menus read the pointer straight from macOS (ADragonPlayerController::GetOsPointer) instead.
 * Slate hit-tests with the same engine cursor, so the same fix is needed one level down: each frame
 * while a screen is up, the bridge reads the OS pointer and button and, when Slate's idea differs,
 * injects FPointerEvents through FSlateApplication::ProcessMouseMoveEvent / ProcessMouseButtonDown /
 * UpEvent. Widgets then work unchanged.
 *
 * Modes (Mode()):
 *  - Off: windowed, or no screen is up. Slate's own pointer is trusted.
 *  - OsFullscreen: the viewport is fullscreen on a Mac (or -PointerBridge forces it). OS pointer
 *    (points over the main display, 0..1) -> window client pixels -> Slate screen space.
 *  - GamePointer: -GamePointer. The software arrow (drawn by SDragonUIRoot at Z 100) is moved by
 *    raw mouse deltas, like ADragonHUD's, and clicks are injected at its position.
 * Dedupe: a button edge is injected only if no genuine event for that edge arrived in the last
 * 60 ms or the last 2 frames, whichever is longer (FDragonInputPreprocessor reports genuine ones), "one source only, so a press is never
 * counted twice", as the canvas menus did. The other way round too: a genuine left-button event is
 * held back when it lands where the engine's stale cursor is (not where the pointer is), or when we
 * injected the same edge within 60 ms; in GamePointer mode the genuine left button, wheel and moves
 * are always replaced by injected ones at the arrow. Slate's synthetic cursor moves (which re-hover
 * at the engine's cursor) are switched off while the bridge owns the position.
 * Unattended runs (-AutoShot, -Bench, -UiNavTest) keep it Off so the OS pointer never touches a
 * shot. -PointerBridge=on forces OsFullscreen, -PointerBridge=off disables it; -UiTrace logs every
 * injected click with both positions to Saved/UiTrace.txt (the cursor tests).
 */
class DRAGONFLIGHT_API FDragonPointerBridge
{
public:
	enum class EMode : uint8
	{
		Off,
		OsFullscreen,
		GamePointer
	};

	static FDragonPointerBridge& Get();
	/** Called by UDragonUISubsystem::Tick every frame (also while paused). bUiActive: a screen with a pointer is up. */
	void Tick(float RealDt, bool bUiActive);
	EMode Mode() const { return CurrentMode; }
	bool IsInjecting() const { return bInjecting; }
	/**
	 * GamePointer mode: the arrow's position in the game viewport widget's (SViewport's) local units,
	 * and whether to draw it. A widget under a DPI scaler should prefer GetSoftwarePointerScreen and
	 * its own geometry (AllottedGeometry.AbsoluteToLocal), which is exact at any UI scale.
	 */
	bool GetSoftwarePointer(FVector2D& OutLocal) const;
	/** GamePointer mode: the arrow's position in Slate screen space (desktop pixels). False when not in GamePointer mode. */
	bool GetSoftwarePointerScreen(FVector2D& OutScreen) const;
	/** From FDragonInputPreprocessor: a real button event happened now. */
	void NoteGenuineButton(const FKey& Button, bool bDown);
	/**
	 * From FDragonInputPreprocessor: the rebind capture took this press as its answer. The bridge
	 * must not replay its edge (or the matching release) as a click at the pointer, which would
	 * land on the cell under it and open a new capture.
	 */
	void SwallowPress(const FKey& Button);
	/** From FDragonInputPreprocessor: raw mouse movement (GamePointer mode). */
	void NoteRawDelta(const FVector2D& Delta);
	void Reset();

private:
	FDragonPointerBridge() = default;
	EMode ChooseMode(bool bUiActive) const;
	bool OsToSlateScreen(const FVector2D& OsUV, FVector2D& OutScreen) const;
	void InjectMove(const FVector2D& ScreenPos);
	void InjectButton(const FVector2D& ScreenPos, bool bDown);
	void InjectWheel(const FVector2D& ScreenPos, float Delta);
	/** The game window's client area in Slate screen space. */
	bool ClientRect(FVector2D& OutMin, FVector2D& OutMax) const;
	/** Slate.EnableSyntheticCursorMoves: off while the bridge owns the position (they would re-hover at the stale one). */
	void SetSyntheticMoves(bool bOn);
	void Trace(const TCHAR* What, const FVector2D& At) const;

	// The preprocessor asks these before letting a genuine event through (see its comment).
	friend class FDragonInputPreprocessor;
	bool WantsButton(const FPointerEvent& Event, bool bDown) const;
	bool WantsWheel(const FPointerEvent& Event);
	bool WantsMove() const;

	EMode CurrentMode = EMode::Off;
	bool bInjecting = false;
	bool bLeftWas = false;
	FVector2D LastScreen = FVector2D(-1.0, -1.0);
	FVector2D SoftScreen = FVector2D::ZeroVector;
	FVector2D PendingDelta = FVector2D::ZeroVector;
	double GenuineDownAt = -1.0;
	double GenuineUpAt = -1.0;
	bool bSoftInit = false;
	double InjectedDownAt = -1.0;   // our own edges, so a late genuine copy of the same edge is dropped
	double InjectedUpAt = -1.0;
	double LastInjectAt = -1.0;
	float PendingWheel = 0.f;
	bool bStale = false;            // OsFullscreen: Slate's cursor disagreed with the OS (inject moves)
	bool bSynthOff = false;
	bool bSynthWas = true;
	bool bHeldByUs = false;         // we injected a down and owe an up
	// Frames as well as time: a hitch longer than the 60 ms window must not split one press in two.
	uint64 GenuineDownFrame = 0;
	uint64 GenuineUpFrame = 0;
	uint64 InjectedDownFrame = 0;
	uint64 InjectedUpFrame = 0;
	// The capture's press (SwallowPress): its down edge and then its up edge are not replayed.
	bool bSwallowDown = false;
	bool bSwallowUp = false;
	double SwallowAt = -1.0;
	// GamePointer on a Mac: the hand is read from the OS cursor's travel (no capture, no raw input
	// over a UI-only screen), the cursor recentred before it reaches an edge.
	bool bOsDeltas = false;
	FVector2D LastOsUV = FVector2D(-1.0, -1.0);
	bool SkipEdge(bool bDown, bool bGenuineSeen);
	bool IsRecent(double At, uint64 Frame, double Now) const;
};
