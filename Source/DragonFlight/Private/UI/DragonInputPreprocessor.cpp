#include "UI/DragonInput.h"
#include "Core/DragonBindingsCore.h"
#include "DragonCoreBridge.h"
#include "DragonFlight.h"
#include "UI/DragonUISettings.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/InputDeviceSubsystem.h"
#include "HAL/PlatformTime.h"

// FDragonInputPreprocessor (SYS_UI §12.3, IMPL_M1C §5.3): which device the player is on (glyphs,
// the cursor rule), the Controls page's key capture, and the pointer bridge's genuine-event notes.
// It sees every Slate input event first and lets everything through except a captured key and the
// pointer events the bridge replaces, so flight input is untouched.

namespace
{
	/** Stick or trigger travel that counts as "on the pad" (a resting stick drifts below this). */
	constexpr float PadAnalogThreshold = 0.35f;
	/** Mouse travel (px) that counts as "on the mouse": a nudged desk is not a device change. */
	constexpr double MouseTravelPx = 4.0;
	/** A device must hold for this long before glyphs swap, so mixed input does not flicker. */
	constexpr double HysteresisS = 0.100;
	/** How often the pad family is re-read while the pad is in use (a controller can be swapped). */
	constexpr double FamilyRecheckS = 1.0;

	TWeakPtr<FDragonInputPreprocessor> GRegistered;

	bool IsPadKey(const FKey& Key)
	{
		return Key.IsGamepadKey();
	}

	/** The capture's device filter: keyboard, mouse or pad, by key name (same rule as bindings.json). */
	bool CaptureAllows(EDragonDevices Allowed, const FKey& Key)
	{
		switch (DragonCore::Bindings::DeviceOf(DragonBridge::ToStd(Key.GetFName())))
		{
		case DragonCore::Bindings::Device::Pad: return EnumHasAnyFlags(Allowed, EDragonDevices::Pad);
		case DragonCore::Bindings::Device::Mouse: return EnumHasAnyFlags(Allowed, EDragonDevices::Mouse);
		case DragonCore::Bindings::Device::Keyboard: return EnumHasAnyFlags(Allowed, EDragonDevices::Keyboard);
		default: return false;
		}
	}
}

TSharedRef<FDragonInputPreprocessor> FDragonInputPreprocessor::Create()
{
	TSharedRef<FDragonInputPreprocessor> Made = MakeShared<FDragonInputPreprocessor>();
	GRegistered = Made;
	return Made;
}

FDragonInputPreprocessor* FDragonInputPreprocessor::Get()
{
	// Weak: the subsystem owns it; once it is unregistered and dropped, glyphs fall back to keyboard.
	return GRegistered.Pin().Get();
}

// ---------------------------------------------------------------------------------------------
// Device detection
// ---------------------------------------------------------------------------------------------

void FDragonInputPreprocessor::Note(EUiInputDevice Seen)
{
	if (Seen == Device)
	{
		// The current device spoke again: a pending switch was only a stray event.
		Pending = Device;
		if (Seen == EUiInputDevice::Gamepad) MouseTravel = FVector2D::ZeroVector;
		return;
	}
	if (Pending != Seen)
	{
		Pending = Seen;
		PendingSince = FPlatformTime::Seconds();
	}
}

void FDragonInputPreprocessor::DetectPadFamily(const FPlatformUserId& User)
{
	const double Now = FPlatformTime::Seconds();
	if (FamilyCheckedAt >= 0.0 && Now - FamilyCheckedAt < FamilyRecheckS) return;
	FamilyCheckedAt = Now;
	const UInputDeviceSubsystem* Devices = UInputDeviceSubsystem::Get();
	if (!Devices) return;
	// The Mac GameController backend names the hardware ("DualSense Wireless Controller"...); XInput
	// and unknown pads read as Xbox, which is also the glyph fallback.
	const FString Id = Devices->GetMostRecentlyUsedHardwareDevice(User).HardwareDeviceIdentifier.ToString();
	if (Id.IsEmpty()) return;
	static const TCHAR* const PlayStation[] = { TEXT("DualSense"), TEXT("DualShock"), TEXT("PS4"), TEXT("PS5") };
	EUiPadFamily Family = EUiPadFamily::Xbox;
	for (const TCHAR* Name : PlayStation)
	{
		if (Id.Contains(Name, ESearchCase::IgnoreCase)) Family = EUiPadFamily::PlayStation;
	}
	if (Family != DetectedFamily)
	{
		DetectedFamily = Family;
		UE_LOG(LogDragon, Log, TEXT("[UI] pad family: %s (%s)"), Family == EUiPadFamily::PlayStation ? TEXT("PlayStation") : TEXT("Xbox"), *Id);
		// Glyphs listen to device changes only; a family change on the pad is one for them too.
		if (Device == EUiInputDevice::Gamepad) OnDeviceChanged.Broadcast(Device);
	}
}

EUiPadFamily FDragonInputPreprocessor::GetPadFamily() const
{
	switch (FDragonUISettings::Get().PromptStyle)
	{
	case EDragonPromptStyle::Xbox: return EUiPadFamily::Xbox;
	case EDragonPromptStyle::PlayStation: return EUiPadFamily::PlayStation;
	default: return DetectedFamily;
	}
}

EUiInputDevice FDragonInputPreprocessor::GetGlyphDevice() const
{
	switch (FDragonUISettings::Get().PromptStyle)
	{
	case EDragonPromptStyle::Keyboard: return EUiInputDevice::KeyboardMouse;
	case EDragonPromptStyle::Xbox:
	case EDragonPromptStyle::PlayStation: return EUiInputDevice::Gamepad;
	default: return Device;
	}
}

void FDragonInputPreprocessor::Tick(const float DeltaTime, FSlateApplication& SlateApp, TSharedRef<ICursor> Cursor)
{
	const double Now = FPlatformTime::Seconds();
	if (Pending != Device && Now - PendingSince >= HysteresisS)
	{
		Device = Pending;
		MouseTravel = FVector2D::ZeroVector;
		UE_LOG(LogDragon, Verbose, TEXT("[UI] input device: %s"), Device == EUiInputDevice::Gamepad ? TEXT("pad") : TEXT("keyboard+mouse"));
		OnDeviceChanged.Broadcast(Device);
	}

	// The capture's timeout runs here, on the game thread, as its callback must.
	FDragonActions& Actions = FDragonActions::Get();
	if (Actions.IsCapturing() && Now >= Actions.CaptureDeadline) Actions.FinishCapture(EDragonCaptureResult::TimedOut, FKey());
}

// ---------------------------------------------------------------------------------------------
// Capture
// ---------------------------------------------------------------------------------------------

bool FDragonInputPreprocessor::TryCapture(const FKey& Key)
{
	FDragonActions& Actions = FDragonActions::Get();
	if (!Actions.IsCapturing()) return false;
	// Esc and Backspace are the capture's own keys on every cell (SYS_UI §12.2); everything else
	// is taken if it belongs to the cell's device and swallowed if not, so nothing navigates away.
	if (Key == EKeys::Escape) Actions.FinishCapture(EDragonCaptureResult::Cancelled, FKey());
	else if (Key == EKeys::BackSpace) Actions.FinishCapture(EDragonCaptureResult::Cleared, FKey());
	else if (Key.IsValid() && !Key.IsAnalog() && CaptureAllows(Actions.CaptureAllowed, Key)) Actions.FinishCapture(EDragonCaptureResult::Captured, Key);
	return true;
}

// ---------------------------------------------------------------------------------------------
// Events
// ---------------------------------------------------------------------------------------------

bool FDragonInputPreprocessor::HandleKeyDownEvent(FSlateApplication& SlateApp, const FKeyEvent& InKeyEvent)
{
	const FKey Key = InKeyEvent.GetKey();
	const bool bPad = IsPadKey(Key);
	Note(bPad ? EUiInputDevice::Gamepad : EUiInputDevice::KeyboardMouse);
	if (bPad) DetectPadFamily(InKeyEvent.GetPlatformUserId());
	if (FDragonActions::Get().IsCapturing())
	{
		// OS auto-repeat of the key that opened the capture must not be taken as the answer.
		if (InKeyEvent.IsRepeat()) return true;
		return TryCapture(Key);
	}
	return false;
}

bool FDragonInputPreprocessor::HandleKeyUpEvent(FSlateApplication& SlateApp, const FKeyEvent& InKeyEvent)
{
	// While capturing, ups are swallowed too: half a key press must not reach a widget.
	return FDragonActions::Get().IsCapturing();
}

bool FDragonInputPreprocessor::HandleAnalogInputEvent(FSlateApplication& SlateApp, const FAnalogInputEvent& InAnalogInputEvent)
{
	if (IsPadKey(InAnalogInputEvent.GetKey()) && FMath::Abs(InAnalogInputEvent.GetAnalogValue()) > PadAnalogThreshold)
	{
		Note(EUiInputDevice::Gamepad);
		DetectPadFamily(InAnalogInputEvent.GetPlatformUserId());
	}
	// A deflected stick would move menu focus under an open capture.
	return FDragonActions::Get().IsCapturing();
}

bool FDragonInputPreprocessor::HandleMouseMoveEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent)
{
	FDragonPointerBridge& Bridge = FDragonPointerBridge::Get();
	const FVector2D Delta = FVector2D(MouseEvent.GetCursorDelta());
	// Relayed moves are still the player's hand on the mouse (the bridge only moves them to the
	// right place), so they count as mouse travel; they are not raw deltas, though.
	if (Device != EUiInputDevice::KeyboardMouse || Pending != EUiInputDevice::KeyboardMouse)
	{
		MouseTravel += FVector2D(FMath::Abs(Delta.X), FMath::Abs(Delta.Y));
		if (MouseTravel.X + MouseTravel.Y > MouseTravelPx) Note(EUiInputDevice::KeyboardMouse);
	}
	if (Bridge.IsInjecting()) return false;
	Bridge.NoteRawDelta(Delta);
	return Bridge.WantsMove();
}

bool FDragonInputPreprocessor::HandleButtonDown(const FPointerEvent& MouseEvent)
{
	FDragonPointerBridge& Bridge = FDragonPointerBridge::Get();
	if (Bridge.IsInjecting()) return false;
	Note(EUiInputDevice::KeyboardMouse);
	if (FDragonActions::Get().IsCapturing())
	{
		// The capture's answer is this press: the bridge must not replay it as a click at the
		// pointer (it would land on the cell under it and open a new capture).
		Bridge.NoteGenuineButton(MouseEvent.GetEffectingButton(), true);
		Bridge.SwallowPress(MouseEvent.GetEffectingButton());
		return TryCapture(MouseEvent.GetEffectingButton());
	}
	if (Bridge.WantsButton(MouseEvent, true)) return true;
	Bridge.NoteGenuineButton(MouseEvent.GetEffectingButton(), true);
	return false;
}

bool FDragonInputPreprocessor::HandleMouseButtonDownEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent)
{
	return HandleButtonDown(MouseEvent);
}

bool FDragonInputPreprocessor::HandleMouseButtonDoubleClickEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent)
{
	return HandleButtonDown(MouseEvent);
}

bool FDragonInputPreprocessor::HandleMouseButtonUpEvent(FSlateApplication& SlateApp, const FPointerEvent& MouseEvent)
{
	FDragonPointerBridge& Bridge = FDragonPointerBridge::Get();
	if (Bridge.IsInjecting()) return false;
	if (FDragonActions::Get().IsCapturing()) return true;
	if (Bridge.WantsButton(MouseEvent, false)) return true;
	Bridge.NoteGenuineButton(MouseEvent.GetEffectingButton(), false);
	return false;
}

bool FDragonInputPreprocessor::HandleMouseWheelOrGestureEvent(FSlateApplication& SlateApp, const FPointerEvent& InWheelEvent, const FPointerEvent* InGestureEvent)
{
	FDragonPointerBridge& Bridge = FDragonPointerBridge::Get();
	if (Bridge.IsInjecting()) return false;
	// A trackpad gesture (pinch, swipe) is not a wheel notch and never a binding.
	if (InGestureEvent && InGestureEvent->GetGestureType() != EGestureEvent::None) return false;
	const float Wheel = InWheelEvent.GetWheelDelta();
	if (Wheel == 0.f) return false;
	Note(EUiInputDevice::KeyboardMouse);
	if (FDragonActions::Get().IsCapturing()) return TryCapture(Wheel > 0.f ? EKeys::MouseScrollUp : EKeys::MouseScrollDown);
	return Bridge.WantsWheel(InWheelEvent);
}
