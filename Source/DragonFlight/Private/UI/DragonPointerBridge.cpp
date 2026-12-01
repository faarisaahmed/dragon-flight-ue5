#include "UI/DragonInput.h"
#include "DragonFlight.h"
#include "DragonGameMode.h"
#include "Engine/Engine.h"
#include "CoreGlobals.h"
#include "Engine/GameViewportClient.h"
#include "Framework/Application/SlateApplication.h"
#include "GenericPlatform/GenericApplication.h"
#include "HAL/FileManager.h"
#include "HAL/IConsoleManager.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "Widgets/SViewport.h"
#include "Widgets/SWindow.h"

// FDragonPointerBridge: the Mac fullscreen pointer fix carried from the canvas menus into Slate.
// See DragonInput.h for the why; the short version: fullscreen on the mini's Retina display the
// engine's cursor goes stale, Slate hit-tests with that cursor, so we read the pointer from macOS
// (ADragonPlayerController::GetOsPointer, the same call the canvas menus used) and hand Slate
// pointer events at the right place.

namespace
{
	/** A press and its genuine twin closer than this are one press (the canvas menus' rule)... */
	constexpr double EdgeWindowS = 0.060;
	/** ...or closer than this many frames: the twin arrives at most a frame later (OS state read in
	 *  this frame's tick, its NSEvent pumped at the start of the next), however long that frame is. */
	constexpr uint64 EdgeFrames = 2;
	/** A swallowed press whose edge never showed (the mode changed) is forgotten after this. */
	constexpr double SwallowForgetS = 0.5;
	/** GamePointer (Mac): the OS cursor is recentred once it strays this far (0..1 of the display) from the middle. */
	constexpr double OsRecentreUV = 0.25;
	/** With synthetic moves off, a still pointer is re-sent this often so hover follows a UI that moved under it. */
	constexpr double RefreshS = 0.10;
	/** ADragonHUD's PointerSpeed (software arrow speed per 1080 lines of height). */
	constexpr double SoftPointerSpeed = 1.2;

	const TCHAR* ModeName(FDragonPointerBridge::EMode M)
	{
		switch (M)
		{
		case FDragonPointerBridge::EMode::OsFullscreen: return TEXT("os-fullscreen");
		case FDragonPointerBridge::EMode::GamePointer: return TEXT("game-pointer");
		default: return TEXT("off");
		}
	}

	/** -PointerBridge=on|off: +1 forced on, -1 off, 0 automatic. */
	int32 ForcedMode()
	{
		static const int32 Forced = []()
		{
			FString V;
			if (!FParse::Value(FCommandLine::Get(), TEXT("PointerBridge="), V)) return 0;
			if (V.Equals(TEXT("on"), ESearchCase::IgnoreCase) || V == TEXT("1")) return 1;
			if (V.Equals(TEXT("off"), ESearchCase::IgnoreCase) || V == TEXT("0")) return -1;
			return 0;
		}();
		return Forced;
	}

	bool IsUnattended()
	{
		// Shots and benchmarks must not depend on where the mini's pointer happens to rest.
		static const bool bUnattended = FParse::Param(FCommandLine::Get(), TEXT("AutoShot")) || FParse::Param(FCommandLine::Get(), TEXT("Bench"))
			|| FParse::Param(FCommandLine::Get(), TEXT("UiNavTest"));
		return bUnattended;
	}

	bool WantsGamePointer()
	{
		static const bool bGamePointer = FParse::Param(FCommandLine::Get(), TEXT("GamePointer"));
		return bGamePointer;
	}

	bool IsUiTrace()
	{
		static const bool bTrace = FParse::Param(FCommandLine::Get(), TEXT("UiTrace"));
		return bTrace;
	}
}

FDragonPointerBridge& FDragonPointerBridge::Get()
{
	static FDragonPointerBridge Instance;
	return Instance;
}

FDragonPointerBridge::EMode FDragonPointerBridge::ChooseMode(bool bUiActive) const
{
	const int32 Forced = ForcedMode();
	if (Forced < 0 || !bUiActive || !FSlateApplication::IsInitialized() || !GEngine || !GEngine->GameViewport) return EMode::Off;
	if (IsUnattended() && Forced == 0) return EMode::Off;
	if (WantsGamePointer()) return EMode::GamePointer;
	if (Forced > 0) return EMode::OsFullscreen;
#if PLATFORM_MAC
	if (GEngine->GameViewport->IsFullScreenViewport()) return EMode::OsFullscreen;
#endif
	return EMode::Off;
}

void FDragonPointerBridge::Reset()
{
	if (bHeldByUs && FSlateApplication::IsInitialized() && LastScreen.X >= 0.0)
	{
		// Never leave Slate believing the button is down because we pressed it.
		InjectButton(LastScreen, false);
	}
	SetSyntheticMoves(true);
	CurrentMode = EMode::Off;
	bInjecting = false;
	bLeftWas = false;
	LastScreen = FVector2D(-1.0, -1.0);
	SoftScreen = FVector2D::ZeroVector;
	PendingDelta = FVector2D::ZeroVector;
	GenuineDownAt = GenuineUpAt = -1.0;
	InjectedDownAt = InjectedUpAt = -1.0;
	LastInjectAt = -1.0;
	PendingWheel = 0.f;
	bSoftInit = false;
	bStale = false;
	bHeldByUs = false;
	GenuineDownFrame = GenuineUpFrame = InjectedDownFrame = InjectedUpFrame = 0;
	bSwallowDown = bSwallowUp = false;
	SwallowAt = -1.0;
	bOsDeltas = false;
	LastOsUV = FVector2D(-1.0, -1.0);
}

bool FDragonPointerBridge::IsRecent(double At, uint64 Frame, double Now) const
{
	if (At < 0.0) return false;
	return Now - At < EdgeWindowS || (Frame > 0 && GFrameCounter - Frame <= EdgeFrames);
}

bool FDragonPointerBridge::SkipEdge(bool bDown, bool bGenuineSeen)
{
	if (bDown)
	{
		// The capture took this press as its key, or (an open capture, the OS edge seen before its
		// event was pumped) is about to. A genuine press already seen went its own way: the press
		// that opened the capture keeps its release.
		if (bSwallowDown || (!bGenuineSeen && FDragonActions::Get().IsCapturing()))
		{
			bSwallowDown = false;
			bSwallowUp = true;
			return true;
		}
		return false;
	}
	if (!bSwallowUp) return false;
	bSwallowUp = false;
	return true;
}

void FDragonPointerBridge::SwallowPress(const FKey& Button)
{
	if (Button != EKeys::LeftMouseButton || CurrentMode == EMode::Off) return;
	// Already seen as an edge (and skipped under the open capture): nothing left to swallow.
	if (bLeftWas) return;
	bSwallowDown = true;
	SwallowAt = FPlatformTime::Seconds();
}

void FDragonPointerBridge::Tick(float RealDt, bool bUiActive)
{
	(void)RealDt;   // timing uses the platform clock: the edge window must not stretch with a hitch
	const EMode Want = ChooseMode(bUiActive);
	if (Want != CurrentMode)
	{
		const EMode Was = CurrentMode;
		Reset();
		CurrentMode = Want;
		if (Want == EMode::OsFullscreen)
		{
			// Start from the button's current state, so a click that opened the screen is not replayed.
			FVector2D UV;
			bool bLeft = false;
			if (ADragonPlayerController::GetOsPointer(UV, bLeft)) bLeftWas = bLeft;
		}
		else if (Want == EMode::GamePointer)
		{
			SetSyntheticMoves(false);
			bLeftWas = FSlateApplication::Get().GetPressedMouseButtons().Contains(EKeys::LeftMouseButton);
			// The flight park may have detached the cursor this very frame: the hand must move it again.
			ADragonPlayerController::RecentreOsPointer();
		}
		UE_LOG(LogDragon, Log, TEXT("[UI] pointer bridge: %s -> %s"), ModeName(Was), ModeName(Want));
	}
	if (CurrentMode == EMode::Off) return;

	FSlateApplication& App = FSlateApplication::Get();
	const double Now = FPlatformTime::Seconds();
	if (bSwallowDown && Now - SwallowAt > SwallowForgetS) bSwallowDown = false;

	if (CurrentMode == EMode::OsFullscreen)
	{
		FVector2D UV;
		bool bLeft = false;
		FVector2D Screen;
		if (!ADragonPlayerController::GetOsPointer(UV, bLeft) || !OsToSlateScreen(UV, Screen)) return;

		// Only when the engine's cursor is wrong do we take the position over; while it agrees,
		// Slate's own events (and synthetic moves) are right and we stay out of the way.
		const FVector2D SlatePos = FVector2D(App.GetCursorPos());
		if (!bStale && FVector2D::Distance(SlatePos, Screen) > 1.0)
		{
			bStale = true;
			SetSyntheticMoves(false);
			UE_LOG(LogDragon, Log, TEXT("[UI] pointer bridge: engine cursor %.0f,%.0f vs OS %.0f,%.0f: relaying the OS pointer"), SlatePos.X, SlatePos.Y, Screen.X, Screen.Y);
		}
		if (bStale)
		{
			const bool bMoved = LastScreen.X < 0.0 || FVector2D::Distance(Screen, LastScreen) > 0.5;
			if (bMoved || Now - LastInjectAt > RefreshS) InjectMove(Screen);
		}
		else
		{
			LastScreen = Screen;
		}

		if (bLeft != bLeftWas)
		{
			const bool bGenuine = bLeft ? IsRecent(GenuineDownAt, GenuineDownFrame, Now) : IsRecent(GenuineUpAt, GenuineUpFrame, Now);
			if (!SkipEdge(bLeft, bGenuine) && !bGenuine) InjectButton(Screen, bLeft);
			bLeftWas = bLeft;
		}
		if (PendingWheel != 0.f)
		{
			InjectWheel(Screen, PendingWheel);
			PendingWheel = 0.f;
		}
		return;
	}

	// GamePointer: the software arrow, moved by raw deltas like ADragonHUD's.
	FVector2D Min, Max;
	if (!ClientRect(Min, Max)) return;
	if (!bSoftInit)
	{
		SoftScreen = (Min + Max) * 0.5;
		bSoftInit = true;
	}
	const FVector2D Before = SoftScreen;
	FVector2D OsUV;
	bool bOsLeft = false;
	FDisplayMetrics Display;
	App.GetCachedDisplayMetrics(Display);
	if (ADragonPlayerController::GetOsPointer(OsUV, bOsLeft) && Display.PrimaryDisplayWidth > 1 && Display.PrimaryDisplayHeight > 1)
	{
		// A screen up means UI-only input: no capture, no raw deltas, and Slate's move deltas come
		// from the OS cursor's position. So read that travel here (in display pixels, the system's
		// own pointer speed) and recentre the cursor before an edge can stop it.
		bOsDeltas = true;
		if (LastOsUV.X >= 0.0) SoftScreen += (OsUV - LastOsUV) * FVector2D((double)Display.PrimaryDisplayWidth, (double)Display.PrimaryDisplayHeight);
		LastOsUV = OsUV;
		if (FMath::Abs(OsUV.X - 0.5) > OsRecentreUV || FMath::Abs(OsUV.Y - 0.5) > OsRecentreUV)
		{
			ADragonPlayerController::RecentreOsPointer();
			LastOsUV = FVector2D(0.5, 0.5);
		}
	}
	else
	{
		const double K = SoftPointerSpeed * (Max.Y - Min.Y) / 1080.0;
		SoftScreen += PendingDelta * K;
	}
	PendingDelta = FVector2D::ZeroVector;
	SoftScreen.X = FMath::Clamp(SoftScreen.X, Min.X, Max.X - 1.0);
	SoftScreen.Y = FMath::Clamp(SoftScreen.Y, Min.Y, Max.Y - 1.0);
	if (LastScreen.X < 0.0 || FVector2D::Distance(SoftScreen, Before) > 0.25 || Now - LastInjectAt > RefreshS) InjectMove(SoftScreen);

	// Genuine presses still update Slate's pressed set before the preprocessor holds them back,
	// so the set is the real button state; its edges become clicks at the arrow.
	const bool bLeft = App.GetPressedMouseButtons().Contains(EKeys::LeftMouseButton);
	if (bLeft != bLeftWas)
	{
		// Genuine presses never reach Slate here (WantsButton): only the capture's own is noted.
		if (!SkipEdge(bLeft, false)) InjectButton(SoftScreen, bLeft);
		bLeftWas = bLeft;
	}
	if (PendingWheel != 0.f)
	{
		InjectWheel(SoftScreen, PendingWheel);
		PendingWheel = 0.f;
	}
}

bool FDragonPointerBridge::GetSoftwarePointerScreen(FVector2D& OutScreen) const
{
	if (CurrentMode != EMode::GamePointer || !bSoftInit) return false;
	OutScreen = SoftScreen;
	return true;
}

bool FDragonPointerBridge::GetSoftwarePointer(FVector2D& OutLocal) const
{
	FVector2D Screen;
	if (!GetSoftwarePointerScreen(Screen) || !GEngine || !GEngine->GameViewport) return false;
	const TSharedPtr<SViewport> Viewport = GEngine->GameViewport->GetGameViewportWidget();
	if (!Viewport.IsValid()) return false;
	OutLocal = FVector2D(Viewport->GetTickSpaceGeometry().AbsoluteToLocal(Screen));
	return true;
}

void FDragonPointerBridge::NoteGenuineButton(const FKey& Button, bool bDown)
{
	if (Button != EKeys::LeftMouseButton) return;
	(bDown ? GenuineDownAt : GenuineUpAt) = FPlatformTime::Seconds();
	(bDown ? GenuineDownFrame : GenuineUpFrame) = GFrameCounter;
}

void FDragonPointerBridge::NoteRawDelta(const FVector2D& Delta)
{
	// With the OS cursor as the source (Mac) these are the same motion again, or the recentring warp.
	if (CurrentMode == EMode::GamePointer && !bOsDeltas) PendingDelta += Delta;
}

bool FDragonPointerBridge::WantsButton(const FPointerEvent& Event, bool bDown) const
{
	if (CurrentMode == EMode::Off || Event.GetEffectingButton() != EKeys::LeftMouseButton) return false;
	if (CurrentMode == EMode::GamePointer) return true;
	// OsFullscreen: our injected edge already did this press, or the event sits at the stale cursor.
	if (bDown ? IsRecent(InjectedDownAt, InjectedDownFrame, FPlatformTime::Seconds()) : IsRecent(InjectedUpAt, InjectedUpFrame, FPlatformTime::Seconds())) return true;
	return bStale && LastScreen.X >= 0.0 && FVector2D::Distance(FVector2D(Event.GetScreenSpacePosition()), LastScreen) > 2.0;
}

bool FDragonPointerBridge::WantsWheel(const FPointerEvent& Event)
{
	if (CurrentMode == EMode::Off) return false;
	const bool bTake = CurrentMode == EMode::GamePointer
		|| (bStale && LastScreen.X >= 0.0 && FVector2D::Distance(FVector2D(Event.GetScreenSpacePosition()), LastScreen) > 2.0);
	if (bTake) PendingWheel += Event.GetWheelDelta();
	return bTake;
}

bool FDragonPointerBridge::WantsMove() const
{
	return CurrentMode == EMode::GamePointer || (CurrentMode == EMode::OsFullscreen && bStale);
}

bool FDragonPointerBridge::ClientRect(FVector2D& OutMin, FVector2D& OutMax) const
{
	if (!GEngine || !GEngine->GameViewport) return false;
	const TSharedPtr<SWindow> Window = GEngine->GameViewport->GetWindow();
	if (!Window.IsValid()) return false;
	const FSlateRect R = Window->GetClientRectInScreen();
	if (R.Right - R.Left < 2.f || R.Bottom - R.Top < 2.f) return false;
	OutMin = FVector2D(R.Left, R.Top);
	OutMax = FVector2D(R.Right, R.Bottom);
	return true;
}

bool FDragonPointerBridge::OsToSlateScreen(const FVector2D& OsUV, FVector2D& OutScreen) const
{
	// GetOsPointer gives 0..1 over the main display. Fullscreen, the game window IS that display,
	// so its client rectangle (Slate pixels) is the map; that avoids every points/pixels question
	// on Retina. Forced on in a window (-PointerBridge=on), the primary display's pixel size is.
	FVector2D Min, Max;
	if (GEngine && GEngine->GameViewport && GEngine->GameViewport->IsFullScreenViewport())
	{
		if (!ClientRect(Min, Max)) return false;
	}
	else
	{
		FDisplayMetrics M;
		FSlateApplication::Get().GetCachedDisplayMetrics(M);
		if (M.PrimaryDisplayWidth < 2 || M.PrimaryDisplayHeight < 2) return false;
		Min = FVector2D::ZeroVector;
		Max = FVector2D((double)M.PrimaryDisplayWidth, (double)M.PrimaryDisplayHeight);
	}
	OutScreen = Min + FVector2D(FMath::Clamp(OsUV.X, 0.0, 1.0), FMath::Clamp(OsUV.Y, 0.0, 1.0)) * (Max - Min);
	return true;
}

void FDragonPointerBridge::InjectMove(const FVector2D& ScreenPos)
{
	FSlateApplication& App = FSlateApplication::Get();
	const FVector2D From = LastScreen.X >= 0.0 ? LastScreen : ScreenPos;
	FPointerEvent Event(App.GetUserIndexForMouse(), FSlateApplication::CursorPointerIndex, ScreenPos, From,
		App.GetPressedMouseButtons(), EKeys::Invalid, 0.f, App.GetModifierKeys());
	{
		TGuardValue<bool> Guard(bInjecting, true);
		App.ProcessMouseMoveEvent(Event);
	}
	LastScreen = ScreenPos;
	LastInjectAt = FPlatformTime::Seconds();
}

void FDragonPointerBridge::InjectButton(const FVector2D& ScreenPos, bool bDown)
{
	FSlateApplication& App = FSlateApplication::Get();
	// Hover first: the press must land on what is under the pointer now.
	if (LastScreen.X < 0.0 || FVector2D::Distance(LastScreen, ScreenPos) > 0.5) InjectMove(ScreenPos);
	TSet<FKey> Pressed = App.GetPressedMouseButtons();
	if (bDown) Pressed.Add(EKeys::LeftMouseButton);
	else Pressed.Remove(EKeys::LeftMouseButton);
	FPointerEvent Event(App.GetUserIndexForMouse(), FSlateApplication::CursorPointerIndex, ScreenPos, ScreenPos,
		Pressed, EKeys::LeftMouseButton, 0.f, App.GetModifierKeys());
	{
		TGuardValue<bool> Guard(bInjecting, true);
		if (bDown)
		{
			// The native window lets Slate take mouse capture for the press, as for a real one.
			TSharedPtr<FGenericWindow> Native;
			if (GEngine && GEngine->GameViewport)
			{
				if (const TSharedPtr<SWindow> Window = GEngine->GameViewport->GetWindow()) Native = Window->GetNativeWindow();
			}
			App.ProcessMouseButtonDownEvent(Native, Event);
		}
		else
		{
			App.ProcessMouseButtonUpEvent(Event);
		}
	}
	(bDown ? InjectedDownAt : InjectedUpAt) = FPlatformTime::Seconds();
	(bDown ? InjectedDownFrame : InjectedUpFrame) = GFrameCounter;
	bHeldByUs = bDown;
	Trace(bDown ? TEXT("down") : TEXT("up"), ScreenPos);
}

void FDragonPointerBridge::InjectWheel(const FVector2D& ScreenPos, float Delta)
{
	FSlateApplication& App = FSlateApplication::Get();
	FPointerEvent Event(App.GetUserIndexForMouse(), FSlateApplication::CursorPointerIndex, ScreenPos, ScreenPos,
		App.GetPressedMouseButtons(), EKeys::Invalid, Delta, App.GetModifierKeys());
	TGuardValue<bool> Guard(bInjecting, true);
	App.ProcessMouseWheelOrGestureEvent(Event, nullptr);
}

void FDragonPointerBridge::SetSyntheticMoves(bool bOn)
{
	IConsoleVariable* CV = IConsoleManager::Get().FindConsoleVariable(TEXT("Slate.EnableSyntheticCursorMoves"));
	if (!CV) return;
	if (!bOn && !bSynthOff)
	{
		bSynthWas = CV->GetBool();
		CV->Set(false, ECVF_SetByCode);
		bSynthOff = true;
	}
	else if (bOn && bSynthOff)
	{
		CV->Set(bSynthWas, ECVF_SetByCode);
		bSynthOff = false;
	}
}

void FDragonPointerBridge::Trace(const TCHAR* What, const FVector2D& At) const
{
	if (!IsUiTrace()) return;
	// Both positions, as the canvas menus' trace did: where we pressed, and where the engine thinks the cursor is.
	const FVector2D EngineCursor = FSlateApplication::IsInitialized() ? FVector2D(FSlateApplication::Get().GetCursorPos()) : FVector2D::ZeroVector;
	const FString Line = FString::Printf(TEXT("%.3f bridge %s %s at %.0f,%.0f (engine cursor %.0f,%.0f)\n"),
		FPlatformTime::Seconds(), ModeName(CurrentMode), What, At.X, At.Y, EngineCursor.X, EngineCursor.Y);
	FFileHelper::SaveStringToFile(Line, *(FPaths::ProjectSavedDir() / TEXT("UiTrace.txt")), FFileHelper::EEncodingOptions::AutoDetect, &IFileManager::Get(), FILEWRITE_Append);
	UE_LOG(LogDragon, Log, TEXT("[UI] %s"), *Line.TrimEnd());
}
