#pragma once

#include "CoreMinimal.h"
#include "UI/DragonUITypes.h"

class UWorld;

/** How a UI shot is captured. */
enum class EDragonUICapture : uint8
{
	/** Window first; Composite when the window could not reach the size or Slate did not paint. */
	Auto,
	/**
	 * FScreenshotRequest with bShowUI = true: the engine calls FSlateApplication::TakeScreenshot on
	 * the game window, which draws that window (PrivateDrawWindows) into a readback, so Slate is in
	 * the image even under -RenderOffscreen. We bind UGameViewportClient::OnScreenshotCaptured to
	 * receive the pixels (the engine then skips its own file) and write the PNG ourselves.
	 */
	Window,
	/**
	 * The scene without UI (RequestScreenshot(false) + OnScreenshotCaptured) composited with the UI
	 * root drawn by FWidgetRenderer into a render target at the requested size (premultiplied alpha
	 * over). Works at any size on any window; SBackgroundBlur is absent (logged in the shot line).
	 */
	Composite
};

/** One gallery shot (IMPL_M1C §8). */
struct DRAGONFLIGHT_API FDragonUIShotSpec
{
	FString Name;                           // "ui_title_a_1080" (base + "_" + ResTag)
	FString Base;                           // "ui_title_a"
	EDragonScreen Screen = EDragonScreen::None;
	FDragonScreenArgs Args;
	/** Extra screens pushed on top in order (a modal shot pushes Hub then shows a modal). */
	TArray<EDragonScreen> Over;
	FName Modal;                            // a named sample modal ("quit", "rebind_conflict")
	EUiFakeScene Hud = EUiFakeScene::None;
	double FakeTime = 2.0;                  // the fake scene's frozen clock
	bool bTitleCamera = false;              // the title flyover camera (front-end shots)
	int32 TitleShotType = 0;                // ADragonTitleCamera shot 0-3
	bool bVeil = false;                     // ui_veil: a veil held at its region card
	bool bBoot = false;                     // ui_boot: the in-game boot screen held
	EUiInputDevice Device = EUiInputDevice::KeyboardMouse;
	EUiPadFamily PadFamily = EUiPadFamily::Xbox;
	FIntPoint Res = FIntPoint(1920, 1080);
	float TextScale = 1.f;
	FString ResTag;                         // "1080", "uw", "1610", "720t150"
	float SettleS = 1.8f;                   // after IsSettled, before the shutter
	uint8 AtlasScene = 0;                   // EDragonAtlasScene (M3 chart shots)
};

/**
 * AutoShot "ui_" shots (ROADMAP M1C acceptance; IMPL_M1C §8): which screen, which HUD scenario, at
 * which resolution and text scale, captured WITH Slate.
 *
 *   -AutoShot -AutoShotOnly=ui_ [-UiShotRes=1920x1080+2560x1080+1280x800+1280x720@150] [-UiShotCapture=auto|window|composite]
 *
 * Planned only when -AutoShotOnly names a prefix starting "ui_" (or -UiShots is given), so the
 * ordinary gallery (and 40-44) is untouched. Shots are grouped by resolution (four window resizes,
 * not 160). ADragonPhotoDirector calls, for each FShot with UiShot >= 0:
 *   Frame:   Apply(World, Spec)                -> fake on, shot mode, text scale, device, resolution
 *                                                 request, stack built, title camera or chase view
 *   Tick:    IsReady(World, Spec, SinceApply)  -> viewport at size (or 4 s passed), UI settled, + SettleS
 *   Shutter: Capture(World, Spec, File, Done)  -> PNG written, Done(bOk, used mode) logs
 *            "[UI] shot ui_title_a_1080 capture=window 1920x1080 ms=41"
 *   End:     Finish(World)                     -> resolution, settings, fake, stack restored
 */
struct DRAGONFLIGHT_API FDragonUIShots
{
	static bool IsRequested();
	static void Plan(TArray<FDragonUIShotSpec>& Out);
	/** "1920x1080+2560x1080@100+1280x720@150" -> (res, text scale) pairs and their tags. */
	static void ParseResList(const FString& Text, TArray<FDragonUIShotSpec>& OutVariants);
	static bool Apply(UWorld* World, const FDragonUIShotSpec& Spec);
	static bool IsReady(UWorld* World, const FDragonUIShotSpec& Spec, float SinceApplyS);
	static void Capture(UWorld* World, const FDragonUIShotSpec& Spec, const FString& File, TFunction<void(bool /*bOk*/, EDragonUICapture /*Used*/)> Done);
	static void Finish(UWorld* World);
	static EDragonUICapture CaptureModeFromCommandLine();
};
