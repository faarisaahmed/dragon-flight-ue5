#include "UI/DragonUIShot.h"
#include "DragonStoryDirector.h"
#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "UI/DragonAtlasFake.h"
#include "UI/DragonInput.h"
#include "UI/DragonTitleCamera.h"
#include "UI/DragonUIData.h"
#include "UI/DragonUIFake.h"
#include "UI/DragonUIFlow.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/SDragonUIRoot.h"
#include "UI/Screens/SDragonBootScreen.h"
#include "UI/Screens/SDragonCredits.h"
#include "UI/Screens/SDragonScreen.h"
#include "UI/Screens/SDragonVeil.h"
#include "Containers/Ticker.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/TextureRenderTarget2D.h"
#include "Engine/UserInterfaceSettings.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "HAL/FileManager.h"
#include "HAL/PlatformTime.h"
#include "ImageUtils.h"
#include "Input/Events.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include "RenderingThread.h"
#include "Slate/WidgetRenderer.h"
#include "TextureResource.h"
#include "UnrealClient.h"
#include "UnrealEngine.h"
#include "Widgets/SWidget.h"

// The AutoShot interface gallery (IMPL_M1C §2.5, §9.1). The ordinary AutoShot capture reads the
// viewport's render target, which never contains Slate; these shots must, so they are taken from
// the window (FSlateApplication::TakeScreenshot through the bShowUI screenshot path) or, when the
// window cannot give us the pixels, composited from the scene and the UI root drawn offscreen.

namespace
{
	/** Per-base extras the spec struct does not carry (kept here so the public struct stays small). */
	struct FPost
	{
		int32 FocusNav = -1;        // focus GetNavTargets()[i] (Chapters: card III)
		int32 NavDown = 0;          // synthetic Down presses after open (Slots: row 2)
		float CreditsScroll = -1.f;
		bool bRebind = false;       // start a key capture on the first key-bind row
		bool bSkies = false;        // fake Open Skies (Journey without the saga)
		bool bSaga = false;         // M5: the saga filled to the end of Chapter II (UDragonStoryDirector::DebugFillSaga)
		bool bTiund = false;        // M6a: the Tíund's wall filled (Heat on three isles, Reach 1, a doctrine arrived, one coming)
	};

	struct FCapture
	{
		bool bActive = false;
		uint32 Serial = 0;
		FDragonUIShotSpec Spec;
		FString File;
		FString Name;
		EDragonUICapture Mode = EDragonUICapture::Auto;
		bool bWindowPass = true;    // false: the scene pass of a composite
		double StartedAt = 0.0;
		FDelegateHandle Handle;
		TFunction<void(bool, EDragonUICapture)> Done;
	};

	struct FShotState
	{
		bool bApplied = false;
		// what Finish puts back
		float SavedTextScale = 1.f;
		EDragonPromptStyle SavedPrompt = EDragonPromptStyle::Auto;
		bool bSavedFakeOn = false;
		EUiFakeScene SavedScene = EUiFakeScene::None;
		FIntPoint SavedRes = FIntPoint::ZeroValue;
		EWindowMode::Type SavedMode = EWindowMode::Windowed;
		bool bResChanged = false;
		bool bTitleStagedByUs = false;
		bool bSavedScreenMessages = true;
		bool bSavedRendererMessages = true;
		// the shot in progress
		FString Current;
		FPost Post;
		bool bPostDone = false;
		double PostAt = 0.0;
		bool bVeilHeld = false;
		FCapture Capture;
	};

	FShotState& State()
	{
		static FShotState S;
		return S;
	}

	FDragonUISettings& MutableSettings()
	{
		// FDragonUISettings::Get is a mutable static behind a const reference precisely so shots can
		// override in memory without saving (DragonUISettings.cpp); nothing here calls Save.
		return const_cast<FDragonUISettings&>(FDragonUISettings::Get());
	}

	UGameViewportClient* Viewport()
	{
		return GEngine ? GEngine->GameViewport : nullptr;
	}

	FIntPoint ViewportSize()
	{
		const UGameViewportClient* VC = Viewport();
		return (VC && VC->Viewport) ? VC->Viewport->GetSizeXY() : FIntPoint::ZeroValue;
	}

	FString ResTagFor(int32 W, int32 H, float Scale)
	{
		const int32 Pct = FMath::RoundToInt(Scale * 100.f);
		if (W == 1920 && H == 1080 && Pct == 100) return TEXT("1080");
		if (W == 2560 && H == 1080 && Pct == 100) return TEXT("uw");
		if (W == 1280 && H == 800 && Pct == 100) return TEXT("1610");
		if (W == 1280 && H == 720 && Pct == 150) return TEXT("720t150");
		return Pct == 100 ? FString::Printf(TEXT("%dx%d"), W, H) : FString::Printf(TEXT("%dx%dt%d"), W, H, Pct);
	}

	void Find(const TSharedRef<SWidget>& W, const FName& Type, TArray<TSharedRef<SWidget>>& Out, int32 Depth = 0)
	{
		if (Depth > 64) return;
		if (W->GetType() == Type) Out.Add(W);
		FChildren* Kids = W->GetChildren();
		if (!Kids) return;
		for (int32 I = 0; I < Kids->Num(); ++I) Find(Kids->GetChildAt(I), Type, Out, Depth + 1);
	}

	void Key(const FKey& K)
	{
		if (!FSlateApplication::IsInitialized()) return;
		FSlateApplication& App = FSlateApplication::Get();
		App.ProcessKeyDownEvent(FKeyEvent(K, FModifierKeysState(), (uint32)0, false, 0, 0));
		App.ProcessKeyUpEvent(FKeyEvent(K, FModifierKeysState(), (uint32)0, false, 0, 0));
	}

	FText Str(const TCHAR* K) { return FDragonStrings::Get(FName(K)); }

	/** The "quit to title" question as the Journey page asks it (ui_modal). */
	FDragonModalSpec QuitModal(UWorld* World)
	{
		FDragonModalSpec S;
		S.Id = FName(TEXT("quit_title"));
		S.Title = Str(TEXT("ui.modal.quit_title.title"));
		FFormatNamedArguments A;
		A.Add(TEXT("ago"), FDragonUIData::Journey(World).LastSavedAgo);
		FFormatNamedArguments B;
		B.Add(TEXT("last"), FText::FromString(FDragonStrings::Format(TEXT("ui.data.last_saved"), A).ToString() + TEXT(".")));
		S.Body = FDragonStrings::Format(TEXT("ui.modal.body.kept"), B);
		FDragonModalOption Stay;
		Stay.Label = Str(TEXT("ui.modal.stay"));
		Stay.bDefault = true;
		FDragonModalOption Go;
		Go.Label = Str(TEXT("ui.modal.quit_title.confirm"));
		Go.bHoldToConfirm = true;
		S.Options.Add(Stay);
		S.Options.Add(Go);
		S.OnChoice = [](int32 Choice, bool) { UE_LOG(LogDragon, Log, TEXT("[UI] shot modal closed (%d): sample, nothing happens"), Choice); };
		return S;
	}

	/** The base shots of IMPL_M1C §9.1, with their extras. */
	void Bases(TArray<FDragonUIShotSpec>& Out, TMap<FString, FPost>& Posts)
	{
		auto Add = [&Out](const TCHAR* Base, EDragonScreen Screen) -> FDragonUIShotSpec&
		{
			FDragonUIShotSpec& S = Out.AddDefaulted_GetRef();
			S.Base = Base;
			S.Screen = Screen;
			return S;
		};
		auto FrontEnd = [&](const TCHAR* Base, EDragonScreen Screen, int32 Cam) -> FDragonUIShotSpec&
		{
			FDragonUIShotSpec& S = Add(Base, Screen);
			S.bTitleCamera = true;
			S.TitleShotType = Cam;
			S.Args.bFromFrontEnd = true;
			return S;
		};
		Add(TEXT("ui_boot"), EDragonScreen::Boot).bBoot = true;
		{
			FDragonUIShotSpec& V = Add(TEXT("ui_veil"), EDragonScreen::None);
			V.bVeil = true;
			V.SettleS = 0.4f;
		}
		FrontEnd(TEXT("ui_title_a"), EDragonScreen::Title, 0);
		FrontEnd(TEXT("ui_title_b"), EDragonScreen::MainMenu, 2);
		for (int32 Step = 1; Step <= 4; ++Step)
		{
			FrontEnd(*FString::Printf(TEXT("ui_newsaga_%d"), Step), EDragonScreen::NewSaga, 1).Args.Step = Step;
		}
		{
			FDragonUIShotSpec& S = FrontEnd(TEXT("ui_slots"), EDragonScreen::Slots, 3);
			S.Args.Saga = 1;
			S.Args.SlotsMode = EDragonSlotsMode::Load;
			Posts.FindOrAdd(S.Base).NavDown = 1;
		}
		{
			FDragonUIShotSpec& S = FrontEnd(TEXT("ui_chapters"), EDragonScreen::Chapters, 1);
			S.Args.Saga = 1;
			Posts.FindOrAdd(S.Base).FocusNav = 3;
		}
		Posts.FindOrAdd(FrontEnd(TEXT("ui_credits"), EDragonScreen::Credits, 0).Base).CreditsScroll = 900.f;
		FrontEnd(TEXT("ui_settings_front"), EDragonScreen::Settings, 1).Args.Category = EDragonSettingsCategory::Gameplay;

		auto Hub = [&](const TCHAR* Base, EDragonHubTab Tab, const TCHAR* Page) -> FDragonUIShotSpec&
		{
			FDragonUIShotSpec& S = Add(Base, EDragonScreen::Hub);
			S.Args.Tab = Tab;
			S.Args.Page = Page ? FName(Page) : NAME_None;
			return S;
		};
		Hub(TEXT("ui_journey"), EDragonHubTab::Journey, nullptr);
		Posts.FindOrAdd(Hub(TEXT("ui_journey_skies"), EDragonHubTab::Journey, nullptr).Base).bSkies = true;
		Posts.FindOrAdd(Hub(TEXT("ui_skytime"), EDragonHubTab::Journey, TEXT("skytime")).Base).bSkies = true;   // Sky & Time lives in Open Skies only
		Hub(TEXT("ui_dragon"), EDragonHubTab::Journey, TEXT("dragon"));
		Hub(TEXT("ui_chart"), EDragonHubTab::Chart, nullptr);
		// M3: Mór's Chart (FDragonAtlasFake): ink and eagle at zooms 1 and 4, charcoal, and the minimap.
		for (const TCHAR* Nm : { TEXT("ui_chart_ink_z1"), TEXT("ui_chart_ink_z4"), TEXT("ui_chart_eagle_z1"), TEXT("ui_chart_eagle_z4"), TEXT("ui_chart_charcoal") })
		{
			FDragonUIShotSpec& S = Hub(Nm, EDragonHubTab::Chart, nullptr);
			S.AtlasScene = (uint8)FDragonAtlasFake::SceneForShot(Nm);
			S.SettleS = 2.4f;
		}
		{
			// (Integration: the minimap follows the compass's contextual alpha, which the Calm scene fades
			// out; the Objective scene keeps the compass, and so the minimap, up.)
			FDragonUIShotSpec& S = Add(TEXT("ui_minimap"), EDragonScreen::None);
			S.Hud = EUiFakeScene::Objective;
			S.AtlasScene = (uint8)EDragonAtlasScene::Minimap;
		}
		Hub(TEXT("ui_codex"), EDragonHubTab::Saga, nullptr);
		// M5: the Saga, Lore and Hoard leaves with the first two hours written in them (IMPL_M5 §8)
		Posts.FindOrAdd(Hub(TEXT("ui_saga"), EDragonHubTab::Saga, nullptr).Base).bSaga = true;
		Posts.FindOrAdd(Hub(TEXT("ui_lore"), EDragonHubTab::Lore, nullptr).Base).bSaga = true;
		Posts.FindOrAdd(Hub(TEXT("ui_hoard"), EDragonHubTab::Hoard, nullptr).Base).bSaga = true;
		// M6a (IMPL_M6 §6): the chart's Hunters layer (Island Heat hatching, the Reach hood-stamps) and Folk ▸ Tíund
		{
			FDragonUIShotSpec& S = Hub(TEXT("ui_chart_ink_z1_tiund"), EDragonHubTab::Chart, nullptr);
			S.AtlasScene = (uint8)EDragonAtlasScene::InkZ1;
			S.SettleS = 2.4f;
			Posts.FindOrAdd(S.Base).bTiund = true;
		}
		{
			FPost& P = Posts.FindOrAdd(Hub(TEXT("ui_folk_tiund"), EDragonHubTab::Folk, nullptr).Base);
			P.bTiund = true;
			P.bSaga = true;
		}
		struct FCat { const TCHAR* Name; EDragonSettingsCategory Cat; };
		const FCat Cats[] = {
			{ TEXT("gameplay"), EDragonSettingsCategory::Gameplay }, { TEXT("hud"), EDragonSettingsCategory::Hud },
			{ TEXT("display"), EDragonSettingsCategory::Display }, { TEXT("audio"), EDragonSettingsCategory::Audio },
			{ TEXT("controls"), EDragonSettingsCategory::Controls }, { TEXT("access"), EDragonSettingsCategory::Accessibility },
			{ TEXT("data"), EDragonSettingsCategory::Data } };
		for (const FCat& C : Cats)
		{
			// Page names the category too: the hub hands Page to the Settings page (OnShown).
			FDragonUIShotSpec& S = Hub(*FString::Printf(TEXT("ui_settings_%s"), C.Name), EDragonHubTab::Settings, C.Name);
			S.Args.Category = C.Cat;
		}
		{
			// Page "rebind": the Settings page itself starts a capture on the first rebindable cell (a
			// synthetic Enter on the row would land on the row, which is not the focusable cell).
			FDragonUIShotSpec& S = Hub(TEXT("ui_rebind"), EDragonHubTab::Settings, TEXT("rebind"));
			S.Args.Category = EDragonSettingsCategory::Controls;
		}
		{
			FDragonUIShotSpec& S = Hub(TEXT("ui_modal"), EDragonHubTab::Journey, nullptr);
			S.Modal = FName(TEXT("quit_title"));
		}
		Add(TEXT("ui_taken"), EDragonScreen::Taken);

		struct FHud { const TCHAR* Name; EUiFakeScene Scene; };
		const FHud Huds[] = {
			{ TEXT("calm"), EUiFakeScene::Calm }, { TEXT("objective"), EUiFakeScene::Objective }, { TEXT("prompt"), EUiFakeScene::Prompt },
			{ TEXT("toasts"), EUiFakeScene::Toasts }, { TEXT("subs"), EUiFakeScene::Subtitles }, { TEXT("cutscene"), EUiFakeScene::Cutscene },
			{ TEXT("aim"), EUiFakeScene::Aim }, { TEXT("ground"), EUiFakeScene::Ground }, { TEXT("hurt"), EUiFakeScene::Hurt },
			{ TEXT("arrival"), EUiFakeScene::Arrival }, { TEXT("full"), EUiFakeScene::Everything },
			// M2: the hunt HUD (FDragonUIFakeHunt)
			{ TEXT("near"), EUiFakeScene::Near }, { TEXT("hunted"), EUiFakeScene::Hunted }, { TEXT("snared"), EUiFakeScene::Snared },
			{ TEXT("pinned"), EUiFakeScene::Pinned }, { TEXT("captive"), EUiFakeScene::Captive } };
		for (const FHud& H : Huds)
		{
			FDragonUIShotSpec& S = Add(*FString::Printf(TEXT("ui_hud_%s"), H.Name), EDragonScreen::None);
			S.Hud = H.Scene;
			// the arrival banner runs on its own clock (600 ms in, 3.2 s held): catch it held
			if (H.Scene == EUiFakeScene::Arrival) S.SettleS = 0.3f;
		}
		{
			// M5: the chapter card (FHudBanners, 4.2 s from the objective's first show) caught while it holds
			FDragonUIShotSpec& S = Add(TEXT("ui_chapter_card"), EDragonScreen::None);
			S.Hud = EUiFakeScene::Objective;
			S.SettleS = 0.2f;
		}
		{
			FDragonUIShotSpec& S = Add(TEXT("ui_hud_pad"), EDragonScreen::None);
			S.Hud = EUiFakeScene::Prompt;
			S.Device = EUiInputDevice::Gamepad;
			S.PadFamily = EUiPadFamily::Xbox;
		}
		{
			FDragonUIShotSpec& S = Add(TEXT("ui_hud_ps"), EDragonScreen::None);
			S.Hud = EUiFakeScene::Prompt;
			S.Device = EUiInputDevice::Gamepad;
			S.PadFamily = EUiPadFamily::PlayStation;
		}
	}

	const FPost* PostFor(const FDragonUIShotSpec& Spec)
	{
		static TMap<FString, FPost> Posts;
		if (Posts.Num() == 0)
		{
			TArray<FDragonUIShotSpec> Ignored;
			Bases(Ignored, Posts);
		}
		return Posts.Find(Spec.Base);
	}

	TArray<FString> OnlyTokens()
	{
		TArray<FString> Keep;
		FString Only;
		if (FParse::Value(FCommandLine::Get(), TEXT("AutoShotOnly="), Only)) Only.ParseIntoArray(Keep, TEXT("+"));
		return Keep;
	}

	void SaveSettingsOnce(FShotState& S)
	{
		if (S.bApplied) return;
		S.bApplied = true;
		const FDragonUISettings& Cur = FDragonUISettings::Get();
		S.SavedTextScale = Cur.TextScale;
		S.SavedPrompt = Cur.PromptStyle;
		S.bSavedFakeOn = FDragonUIFake::IsOn();
		S.SavedScene = FDragonUIFake::GetScene();
		S.SavedRes = FIntPoint(GSystemResolution.ResX, GSystemResolution.ResY);
		S.SavedMode = GSystemResolution.WindowMode;
		S.bResChanged = false;
		// The engine's on-screen debug lines (a Lumen exposure warning over the sky) are drawn into
		// the window, so a window capture would show them: off for the gallery.
		if (GEngine)
		{
			S.bSavedScreenMessages = GEngine->bEnableOnScreenDebugMessagesDisplay;
			GEngine->bEnableOnScreenDebugMessagesDisplay = false;
		}
		// and the renderer's own warnings (Lumen's exposure line), which DisableAllScreenMessages governs
		S.bSavedRendererMessages = GAreScreenMessagesEnabled;
		GAreScreenMessagesEnabled = false;
	}

	void WritePng(const FString& File, int32 W, int32 H, const TArray<FColor>& Px, bool& bOk)
	{
		TArray64<uint8> Png;
		FImageUtils::PNGCompressImageArray(W, H, TArrayView64<const FColor>(Px.GetData(), Px.Num()), Png);
		IFileManager::Get().MakeDirectory(*FPaths::GetPath(File), true);
		bOk = Png.Num() > 0 && FFileHelper::SaveArrayToFile(Png, *File);
	}

	void Unbind(FCapture& C)
	{
		if (C.Handle.IsValid())
		{
			UGameViewportClient::OnScreenshotCaptured().Remove(C.Handle);
			C.Handle.Reset();
		}
	}

	void Complete(bool bOk, EDragonUICapture Used, int32 W, int32 H, const TCHAR* Extra)
	{
		FCapture& C = State().Capture;
		Unbind(C);
		C.bActive = false;
		const double Ms = (FPlatformTime::Seconds() - C.StartedAt) * 1000.0;
		const TCHAR* Mode = Used == EDragonUICapture::Window ? TEXT("window") : TEXT("composite");
		if (bOk) { UE_LOG(LogDragon, Display, TEXT("[UI] shot %s capture=%s %dx%d ms=%.0f%s"), *C.Name, Mode, W, H, Ms, Extra); }
		else { UE_LOG(LogDragon, Warning, TEXT("[UI] shot %s capture=%s FAILED%s"), *C.Name, Mode, Extra); }
		TFunction<void(bool, EDragonUICapture)> Done = MoveTemp(C.Done);
		C.Done = nullptr;
		if (Done) Done(bOk, Used);
	}

	/** Bilinear resample of the scene to the size the UI is drawn at (a window that could not grow). */
	void Resample(const TArray<FColor>& Src, int32 SW, int32 SH, TArray<FColor>& Dst, int32 DW, int32 DH)
	{
		Dst.SetNumUninitialized(DW * DH);
		for (int32 Y = 0; Y < DH; ++Y)
		{
			const float FY = FMath::Clamp((Y + 0.5f) * SH / DH - 0.5f, 0.f, (float)(SH - 1));
			const int32 Y0 = (int32)FY, Y1 = FMath::Min(Y0 + 1, SH - 1);
			const float TY = FY - Y0;
			for (int32 X = 0; X < DW; ++X)
			{
				const float FX = FMath::Clamp((X + 0.5f) * SW / DW - 0.5f, 0.f, (float)(SW - 1));
				const int32 X0 = (int32)FX, X1 = FMath::Min(X0 + 1, SW - 1);
				const float TX = FX - X0;
				const FLinearColor A = FLinearColor::FromSRGBColor(Src[Y0 * SW + X0]), B = FLinearColor::FromSRGBColor(Src[Y0 * SW + X1]);
				const FLinearColor C = FLinearColor::FromSRGBColor(Src[Y1 * SW + X0]), D = FLinearColor::FromSRGBColor(Src[Y1 * SW + X1]);
				Dst[Y * DW + X] = FMath::Lerp(FMath::Lerp(A, B, TX), FMath::Lerp(C, D, TX), TY).ToFColor(true);
			}
		}
	}

	/** The UI root drawn offscreen at Size, premultiplied (Slate's blend over a cleared target). */
	bool DrawRoot(UDragonUISubsystem& UI, FIntPoint Size, TArray<FColor>& Out)
	{
		const TSharedPtr<SDragonUIRoot> Root = UI.GetRoot();
		UGameViewportClient* VC = Viewport();
		if (!Root.IsValid() || !VC || Size.X <= 0 || Size.Y <= 0) return false;
		const float Dpi = GetDefault<UUserInterfaceSettings>()->GetDPIScaleBasedOnSize(Size);
		UTextureRenderTarget2D* RT = FWidgetRenderer::CreateTargetFor(FVector2D(Size), TF_Bilinear, true);
		if (!RT) return false;
		// The root leaves the viewport while the widget renderer's own window parents it (a widget has
		// one parent), and goes straight back; the subsystem's focus guard restores focus next tick.
		const TSharedRef<SWidget> RootRef = Root.ToSharedRef();
		VC->RemoveViewportWidgetContent(RootRef);
		{
			// No gamma pass in the renderer: the target is already sRGB (CreateTargetFor(.., true)), and
			// both together encoded twice (the first gallery's ultrawide panels came out a pale grey:
			// Night 21 -> 81).
			FWidgetRenderer Renderer(false, true);
			Renderer.DrawWidget(RT, RootRef, Dpi, FVector2D(Size), 0.f, false);
		}
		VC->AddViewportWidgetContent(RootRef, 10);
		FlushRenderingCommands();
		FTextureRenderTargetResource* Res = RT->GameThread_GetRenderTargetResource();
		const bool bOk = Res && Res->ReadPixels(Out) && Out.Num() == Size.X * Size.Y;
		RT->MarkAsGarbage();
		return bOk;
	}

	void OnPixels(uint32 Serial, int32 W, int32 H, const TArray<FColor>& Px);

	void Request(bool bShowUI)
	{
		FCapture& C = State().Capture;
		C.bWindowPass = bShowUI;
		Unbind(C);
		const uint32 Serial = C.Serial;
		C.Handle = UGameViewportClient::OnScreenshotCaptured().AddLambda([Serial](int32 W, int32 H, const TArray<FColor>& Px) { OnPixels(Serial, W, H, Px); });
		if (bShowUI) FScreenshotRequest::RequestScreenshot(FString(), true, false);
		else FScreenshotRequest::RequestScreenshot(false);
		// A screenshot that never arrives (no viewport draw while minimised, a cancelled request)
		// must not hang the gallery: give up after 4 s of real time.
		FTSTicker::GetCoreTicker().AddTicker(FTickerDelegate::CreateLambda([Serial, bShowUI](float) -> bool
		{
			FCapture& Cap = State().Capture;
			if (Cap.bActive && Cap.Serial == Serial && Cap.bWindowPass == bShowUI)
			{
				if (bShowUI && Cap.Mode == EDragonUICapture::Auto)
				{
					UE_LOG(LogDragon, Warning, TEXT("[UI] shot %s: window capture timed out; compositing"), *Cap.Name);
					Request(false);
				}
				else
				{
					Complete(false, bShowUI ? EDragonUICapture::Window : EDragonUICapture::Composite, 0, 0, TEXT(" (timeout)"));
				}
			}
			return false;
		}), 4.f);
	}

	void OnPixels(uint32 Serial, int32 W, int32 H, const TArray<FColor>& Px)
	{
		FShotState& S = State();
		FCapture& C = S.Capture;
		if (!C.bActive || C.Serial != Serial) return;
		Unbind(C);
		const bool bLegacy = C.Spec.Name.IsEmpty();
		const FIntPoint Want = bLegacy ? FIntPoint(W, H) : C.Spec.Res;
		UDragonUISubsystem* UI = GEngine && GEngine->GameViewport ? UDragonUISubsystem::Get(GEngine->GameViewport->GetWorld()) : nullptr;

		if (C.bWindowPass)
		{
			const bool bSize = W == Want.X && H == Want.Y;
			if (bSize && Px.Num() == W * H)
			{
				bool bOk = false;
				WritePng(C.File, W, H, Px, bOk);
				Complete(bOk, EDragonUICapture::Window, W, H, TEXT(""));
				return;
			}
			if (C.Mode == EDragonUICapture::Auto)
			{
				UE_LOG(LogDragon, Log, TEXT("[UI] shot %s: window gave %dx%d, wanted %dx%d; compositing"), *C.Name, W, H, Want.X, Want.Y);
				Request(false);
				return;
			}
			Complete(false, EDragonUICapture::Window, W, H, TEXT(" (wrong size)"));
			return;
		}

		// Composite: the scene (no UI) under the root drawn offscreen at the requested size.
		TArray<FColor> Scene;
		if (W != Want.X || H != Want.Y) Resample(Px, W, H, Scene, Want.X, Want.Y);
		else Scene = Px;
		TArray<FColor> Ui;
		if (!UI || !DrawRoot(*UI, Want, Ui))
		{
			Complete(false, EDragonUICapture::Composite, Want.X, Want.Y, TEXT(" (widget renderer)"));
			return;
		}
		for (int32 I = 0; I < Scene.Num(); ++I)
		{
			const FColor U = Ui[I];
			FColor& D = Scene[I];
			const int32 InvA = 255 - U.A;
			D.R = (uint8)FMath::Min(255, U.R + (D.R * InvA + 127) / 255);
			D.G = (uint8)FMath::Min(255, U.G + (D.G * InvA + 127) / 255);
			D.B = (uint8)FMath::Min(255, U.B + (D.B * InvA + 127) / 255);
			D.A = 255;
		}
		bool bOk = false;
		WritePng(C.File, Want.X, Want.Y, Scene, bOk);
		Complete(bOk, EDragonUICapture::Composite, Want.X, Want.Y, TEXT(" (no blur)"));
	}

	/** One-time extras once the screen exists and has painted (focus a card, scroll the credits...). */
	void RunPost(UDragonUISubsystem& UI, FShotState& S)
	{
		S.bPostDone = true;
		S.PostAt = FPlatformTime::Seconds();
		const TSharedPtr<SDragonScreen> Top = UI.GetTopWidget();
		if (!Top.IsValid()) return;
		const FPost& P = S.Post;
		if (P.CreditsScroll >= 0.f && Top->GetScreenId() == EDragonScreen::Credits)
		{
			StaticCastSharedPtr<SDragonCredits>(Top)->SetScroll(P.CreditsScroll);
		}
		if (P.FocusNav >= 0 && FSlateApplication::IsInitialized())
		{
			TArray<TSharedRef<SWidget>> Targets;
			Top->GetNavTargets(Targets);
			if (Targets.IsValidIndex(P.FocusNav)) FSlateApplication::Get().SetUserFocus(0, Targets[P.FocusNav], EFocusCause::Navigation);
		}
		for (int32 I = 0; I < P.NavDown; ++I) Key(EKeys::Down);
		if (P.bRebind && FSlateApplication::IsInitialized())
		{
			TArray<TSharedRef<SWidget>> Rows;
			Find(Top.ToSharedRef(), FName(TEXT("SDragonKeyBindRow")), Rows);
			if (Rows.Num() > 0)
			{
				FSlateApplication::Get().SetUserFocus(0, Rows[0], EFocusCause::Navigation);
				Key(EKeys::Enter);      // MenuAccept: the row starts listening (its capture overlay shows)
			}
			else
			{
				UE_LOG(LogDragon, Warning, TEXT("[UI] shot %s: no key-bind row to capture on"), *S.Current);
			}
		}
	}

	void HoldVeil(UDragonUISubsystem& UI, FShotState& S)
	{
		const TSharedPtr<SDragonUIRoot> Root = UI.GetRoot();
		if (!Root.IsValid()) return;
		TArray<TSharedRef<SWidget>> Veils;
		Find(Root.ToSharedRef(), FName(TEXT("SDragonVeil")), Veils);
		if (Veils.Num() == 0) return;
		StaticCastSharedRef<SDragonVeil>(Veils[0])->Hold(true);
		S.bVeilHeld = true;
	}
}

// ------------------------------------------------------------------------------------------------

bool FDragonUIShots::IsRequested()
{
	if (FParse::Param(FCommandLine::Get(), TEXT("UiShots"))) return true;
	for (const FString& T : OnlyTokens())
	{
		if (T.StartsWith(TEXT("ui_")) || T == TEXT("ui")) return true;
	}
	return false;
}

void FDragonUIShots::ParseResList(const FString& Text, TArray<FDragonUIShotSpec>& OutVariants)
{
	OutVariants.Reset();
	TArray<FString> Items;
	Text.Replace(TEXT(","), TEXT("+")).ParseIntoArray(Items, TEXT("+"));
	for (FString Item : Items)
	{
		Item.TrimStartAndEndInline();
		// accept the tags too: "1080", "uw", "1610", "720t150"
		if (Item == TEXT("1080")) Item = TEXT("1920x1080");
		else if (Item == TEXT("uw")) Item = TEXT("2560x1080");
		else if (Item == TEXT("1610")) Item = TEXT("1280x800");
		else if (Item == TEXT("720t150")) Item = TEXT("1280x720@150");
		FString Size = Item, Pct;
		if (!Item.Split(TEXT("@"), &Size, &Pct)) Pct.Reset();
		FString WS, HS;
		if (!Size.Split(TEXT("x"), &WS, &HS)) continue;
		const int32 W = FCString::Atoi(*WS), H = FCString::Atoi(*HS);
		if (W < 320 || H < 240 || W > 7680 || H > 4320) continue;
		const float Scale = Pct.IsEmpty() ? 1.f : FMath::Clamp(FCString::Atof(*Pct) / 100.f, 0.8f, 1.5f);
		FDragonUIShotSpec V;
		V.Res = FIntPoint(W, H);
		V.TextScale = Scale;
		V.ResTag = ResTagFor(W, H, Scale);
		OutVariants.Add(V);
	}
}

void FDragonUIShots::Plan(TArray<FDragonUIShotSpec>& Out)
{
	Out.Reset();
	FString ResText = TEXT("1920x1080+2560x1080+1280x800+1280x720@150");
	FParse::Value(FCommandLine::Get(), TEXT("UiShotRes="), ResText);
	TArray<FDragonUIShotSpec> Variants;
	ParseResList(ResText, Variants);
	if (Variants.Num() == 0)
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] -UiShotRes=%s: no valid sizes; 1920x1080 used"), *ResText);
		ParseResList(TEXT("1920x1080"), Variants);
	}
	TArray<FDragonUIShotSpec> BaseList;
	TMap<FString, FPost> Posts;
	Bases(BaseList, Posts);
	const TArray<FString> Keep = OnlyTokens();
	const bool bAll = FParse::Param(FCommandLine::Get(), TEXT("UiShots")) && Keep.Num() == 0;
	// Grouped by resolution: four window resizes for the whole gallery, not one per shot.
	for (const FDragonUIShotSpec& V : Variants)
	{
		for (const FDragonUIShotSpec& B : BaseList)
		{
			FDragonUIShotSpec S = B;
			S.Res = V.Res;
			S.TextScale = V.TextScale;
			S.ResTag = V.ResTag;
			S.Name = S.Base + TEXT("_") + S.ResTag;
			bool bWanted = bAll;
			for (const FString& K : Keep)
			{
				if (S.Name.StartsWith(K) || S.Base.StartsWith(K)) bWanted = true;
			}
			if (bWanted) Out.Add(MoveTemp(S));
		}
	}
	UE_LOG(LogDragon, Display, TEXT("[UI] gallery: %d shots (%d sizes), capture %s"), Out.Num(), Variants.Num(),
		CaptureModeFromCommandLine() == EDragonUICapture::Window ? TEXT("window") : CaptureModeFromCommandLine() == EDragonUICapture::Composite ? TEXT("composite") : TEXT("auto"));
}

EDragonUICapture FDragonUIShots::CaptureModeFromCommandLine()
{
	FString M;
	if (FParse::Value(FCommandLine::Get(), TEXT("UiShotCapture="), M))
	{
		if (M.Equals(TEXT("window"), ESearchCase::IgnoreCase)) return EDragonUICapture::Window;
		if (M.Equals(TEXT("composite"), ESearchCase::IgnoreCase)) return EDragonUICapture::Composite;
	}
	return EDragonUICapture::Auto;
}

bool FDragonUIShots::Apply(UWorld* World, const FDragonUIShotSpec& Spec)
{
	UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
	if (!UI)
	{
		UE_LOG(LogDragon, Warning, TEXT("[UI] shot %s: no UI subsystem (-LegacyHud?)"), *Spec.Name);
		return false;
	}
	FShotState& S = State();
	SaveSettingsOnce(S);
	S.Current = Spec.Name;
	const FPost* Post = PostFor(Spec);
	S.Post = Post ? *Post : FPost();
	S.bPostDone = false;
	S.bVeilHeld = false;
	if (FDragonActions::Get().IsCapturing()) FDragonActions::Get().CancelCapture();

	// 1. data and clocks: fake on, the scene frozen so every frame is repeatable
	FDragonUIFake::SetOn(true);
	FDragonUIFake::SetSagaMode(!S.Post.bSkies);
	if (S.Post.bSaga)
		if (UDragonStoryDirector* SD = UDragonStoryDirector::Get(World)) SD->DebugFillSaga();
	if (S.Post.bTiund)
		if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World)) Hunt->DebugTiund();
	FDragonUIFake::SetScene(Spec.Hud);
	FDragonUIFake::SetFrozenTime(Spec.FakeTime);
	UI->SetShotMode(true);

	// 2. text scale and glyph family, in memory only (never saved)
	FDragonUISettings& Mut = MutableSettings();
	Mut.TextScale = Spec.TextScale;
	Mut.PromptStyle = Spec.Device == EUiInputDevice::KeyboardMouse ? EDragonPromptStyle::Keyboard
		: Spec.PadFamily == EUiPadFamily::PlayStation ? EDragonPromptStyle::PlayStation : EDragonPromptStyle::Xbox;
	FDragonUIStyle::Invalidate();

	// 3. window size (applied by the engine next frame; IsReady waits for it)
	if (ViewportSize() != Spec.Res)
	{
		FSystemResolution::RequestResolutionChange(Spec.Res.X, Spec.Res.Y, EWindowMode::Windowed);
		S.bResChanged = true;
	}

	// 4. the title flyover for front-end shots; leave it for everything else
	if (Spec.bTitleCamera)
	{
		if (!FDragonUIFlow::IsTitleWorldStaged())
		{
			FDragonUIFlow::StageTitleWorld(World);
			S.bTitleStagedByUs = true;
		}
		if (ADragonTitleCamera* Cam = ADragonTitleCamera::Get(World)) Cam->HoldShot(Spec.TitleShotType);
	}
	else if (S.bTitleStagedByUs && FDragonUIFlow::IsTitleWorldStaged())
	{
		FDragonUIFlow::LeaveTitleWorld(World);
		S.bTitleStagedByUs = false;
	}

	// 5. the stack (a veil held by the ui_veil shot would otherwise cover every shot after it)
	if (UI->IsVeiled()) UI->AbortVeil();
	if (UI->IsModalOpen()) UI->CloseModal(-1);
	if (Spec.bBoot)
	{
		UI->ResetTo(EDragonScreen::Boot);
		const TSharedPtr<SDragonScreen> Top = UI->GetTopWidget();
		if (Top.IsValid() && Top->GetScreenId() == EDragonScreen::Boot) StaticCastSharedPtr<SDragonBootScreen>(Top)->Hold(true);
	}
	else if (Spec.bVeil)
	{
		UI->ResetTo(EDragonScreen::None);
		FDragonVeilJob Job;
		Job.bWaitForWorld = false;
		Job.MinSeconds = 0.2f;
		Job.MaxSeconds = 2.f;
		Job.bShowRegion = true;
		UI->RunVeil(MoveTemp(Job));
		HoldVeil(*UI, S);
	}
	else
	{
		UI->ResetTo(Spec.Screen, Spec.Args);
		for (const EDragonScreen Over : Spec.Over) UI->Push(Over, Spec.Args);
		if (Spec.Modal == FName(TEXT("quit_title"))) UI->ShowModal(QuitModal(World));
	}
	UE_LOG(LogDragon, Log, TEXT("[UI] shot %s: applied (%dx%d, text %.0f %%, %s)"), *Spec.Name, Spec.Res.X, Spec.Res.Y, Spec.TextScale * 100.f,
		Spec.Hud != EUiFakeScene::None ? FDragonUIFake::SceneName(Spec.Hud) : TEXT("screen"));
	if (Spec.AtlasScene) FDragonAtlasFake::Apply(World, (EDragonAtlasScene)Spec.AtlasScene);
	return true;
}

bool FDragonUIShots::IsReady(UWorld* World, const FDragonUIShotSpec& Spec, float SinceApplyS)
{
	UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
	if (!UI) return SinceApplyS > 2.f;
	FShotState& S = State();
	const bool bSize = ViewportSize() == Spec.Res;
	// the window may never reach an ultrawide size offscreen: after 4 s Capture composites instead
	if (!bSize && SinceApplyS < 4.f) return false;
	if (!UI->WasRootPaintedRecently()) return SinceApplyS > 10.f;
	if (Spec.bVeil)
	{
		if (!S.bVeilHeld) HoldVeil(*UI, S);
		// fade in (450 ms), the short work, then the card: held there
		return S.bVeilHeld && SinceApplyS > 2.6f;
	}
	if (!S.bPostDone && SinceApplyS > 0.4f) RunPost(*UI, S);
	if (!S.bPostDone || FPlatformTime::Seconds() - S.PostAt < 0.6) return false;
	// HUD scenes animate on purpose (the banner, a filling hold): their frame is fixed by the fake clock
	if (Spec.Hud != EUiFakeScene::None) return SinceApplyS > 1.f;
	return UI->IsSettled() || SinceApplyS > 8.f;
}

void FDragonUIShots::Capture(UWorld* World, const FDragonUIShotSpec& Spec, const FString& File, TFunction<void(bool, EDragonUICapture)> Done)
{
	FShotState& S = State();
	FCapture& C = S.Capture;
	if (C.bActive)
	{
		// a capture still in flight: finish it as failed rather than leak its callback
		Complete(false, C.Mode, 0, 0, TEXT(" (superseded)"));
	}
	C.bActive = true;
	++C.Serial;
	C.Spec = Spec;
	C.File = File;
	C.Name = Spec.Name.IsEmpty() ? FPaths::GetBaseFilename(File) : Spec.Name;
	C.Mode = CaptureModeFromCommandLine();
	C.StartedAt = FPlatformTime::Seconds();
	C.Done = MoveTemp(Done);
	const UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
	const bool bLegacy = Spec.Name.IsEmpty();
	const bool bWindowOk = UI && UI->WasRootPaintedRecently() && (bLegacy || ViewportSize() == Spec.Res);
	if (C.Mode == EDragonUICapture::Window || (C.Mode == EDragonUICapture::Auto && bWindowOk))
	{
		Request(true);
	}
	else
	{
		if (C.Mode == EDragonUICapture::Auto)
		{
			UE_LOG(LogDragon, Log, TEXT("[UI] shot %s: window not usable (%s); compositing"), *C.Name,
				!UI ? TEXT("no UI") : !UI->WasRootPaintedRecently() ? TEXT("root not painted") : TEXT("size"));
		}
		Request(false);
	}
}

void FDragonUIShots::Finish(UWorld* World)
{
	FDragonAtlasFake::Restore(World);
	FShotState& S = State();
	if (!S.bApplied) return;
	if (S.Capture.bActive) Complete(false, S.Capture.Mode, 0, 0, TEXT(" (finished early)"));
	if (FDragonActions::Get().IsCapturing()) FDragonActions::Get().CancelCapture();
	UDragonUISubsystem* UI = UDragonUISubsystem::Get(World);
	if (UI)
	{
		if (UI->IsModalOpen()) UI->CloseModal(-1);
		UI->ResetTo(EDragonScreen::None);
		UI->SetShotMode(false);
	}
	if (S.bTitleStagedByUs && FDragonUIFlow::IsTitleWorldStaged()) FDragonUIFlow::LeaveTitleWorld(World);
	S.bTitleStagedByUs = false;
	FDragonUISettings& Mut = MutableSettings();
	Mut.TextScale = S.SavedTextScale;
	Mut.PromptStyle = S.SavedPrompt;
	FDragonUIStyle::Invalidate();
	FDragonUIFake::SetFrozenTime(-1.0);
	FDragonUIFake::SetScene(S.SavedScene);
	FDragonUIFake::SetSagaMode(true);
	FDragonUIFake::SetOn(S.bSavedFakeOn);
	if (S.bResChanged && S.SavedRes.X > 0 && S.SavedRes.Y > 0)
	{
		FSystemResolution::RequestResolutionChange(S.SavedRes.X, S.SavedRes.Y, S.SavedMode);
	}
	if (GEngine) GEngine->bEnableOnScreenDebugMessagesDisplay = S.bSavedScreenMessages;
	GAreScreenMessagesEnabled = S.bSavedRendererMessages;
	UE_LOG(LogDragon, Log, TEXT("[UI] gallery finished: settings, fake data, stack and window restored"));
	S = FShotState();
}
