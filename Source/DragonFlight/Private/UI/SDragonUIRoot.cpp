#include "UI/SDragonUIRoot.h"
#include "UI/Chart/SDragonChart.h"
#include "DragonFlight.h"
#include "DragonGameMode.h"
#include "DragonReport.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIFlow.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUITune.h"
#include "UI/Screens/SDragonScreen.h"
#include "UI/Screens/SDragonHub.h"
#include "UI/Screens/SDragonJourneyPage.h"
#include "UI/Screens/SDragonSettingsPage.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Engine/Engine.h"
#include "Engine/LocalPlayer.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/GameUserSettings.h"
#include "Input/CursorReply.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/Layout/SBackgroundBlur.h"
#include "Widgets/SNullWidget.h"

// The root of the interface (IMPL_M1C §1, §2.2): the layer stack, the keys that work on every screen,
// and the two things drawn over everything (the report notice and the -GamePointer arrow).

namespace
{
	/** Is a text field taking typing? Then letters, '/' and Backspace belong to it, not to global keys. */
	bool IsTextEditing()
	{
		if (!FSlateApplication::IsInitialized()) return false;
		const TSharedPtr<SWidget> F = FSlateApplication::Get().GetUserFocusedWidget(0);
		if (!F.IsValid()) return false;
		static const FName Single(TEXT("SEditableText")), Multi(TEXT("SMultiLineEditableText"));
		const FName T = F->GetType();
		// M3: a pin label being typed on Mór's Chart is text entry too (M, T, / and F6 must not fire hub shortcuts).
		static const FName Chart(TEXT("SDragonChart"));
		if (T == Chart) return StaticCastSharedPtr<SDragonChart>(F)->IsTypingLabel();
		return T == Single || T == Multi;
	}

	ADragonPlayerController* PlayerControllerOf(const UDragonUISubsystem* UI)
	{
		ULocalPlayer* LP = UI ? UI->GetLocalPlayer() : nullptr;
		UWorld* World = LP ? LP->GetWorld() : nullptr;
		return (LP && World) ? Cast<ADragonPlayerController>(LP->GetPlayerController(World)) : nullptr;
	}

	/** Settings ▸ Controls on top: the hub's Settings tab on Controls, or the Settings screen on Controls. */
	bool IsOnControls(const TSharedPtr<SDragonScreen>& Top)
	{
		if (!Top.IsValid()) return false;
		if (Top->GetScreenId() == EDragonScreen::Settings)
			return StaticCastSharedPtr<SDragonSettingsScreen>(Top)->GetCategory() == EDragonSettingsCategory::Controls;
		if (Top->GetScreenId() != EDragonScreen::Hub) return false;
		const TSharedPtr<SDragonHub> Hub = StaticCastSharedPtr<SDragonHub>(Top);
		if (Hub->GetActiveTab() != EDragonHubTab::Settings) return false;
		const TSharedPtr<SDragonSettingsPage> Page = StaticCastSharedPtr<SDragonSettingsPage>(Hub->GetPage(EDragonHubTab::Settings));
		return Page.IsValid() && Page->GetCategory() == EDragonSettingsCategory::Controls;
	}

	/** Low quality has no blur (it costs a full-screen downsample chain); the dim gets denser instead. */
	bool IsLowQuality()
	{
		const UGameUserSettings* S = GEngine ? GEngine->GetGameUserSettings() : nullptr;
		return S && S->GetOverallScalabilityLevel() == 0;
	}
}

void SDragonUIRoot::Construct(const FArguments& InArgs)
{
	Owner = InArgs._Owner;
	// The root itself never takes a click: screens are Visible, the HUD hit-test invisible, and a
	// click on bare world while flying must reach the game viewport.
	SetVisibility(EVisibility::SelfHitTestInvisible);

	TSharedRef<SBackgroundBlur> Blur = SNew(SBackgroundBlur)
		.bApplyAlphaToBlur(false)
		.BlurStrength(this, &SDragonUIRoot::GetBlurStrength)
		.Padding(FMargin(0.f))
		[
			SNew(SImage)
			.Image(FDragonUIStyle::White())
			.ColorAndOpacity(this, &SDragonUIRoot::GetScrimColor)
		];
	Blur->SetVisibility(EVisibility::Collapsed);
	ScrimWidget = Blur;

	ChildSlot
	[
		SAssignNew(Layers, SOverlay)
		+ SOverlay::Slot(0).Expose(HudSlot)
		[
			SNullWidget::NullWidget
		]
		+ SOverlay::Slot(15)
		[
			Blur
		]
		+ SOverlay::Slot(20)
		[
			SAssignNew(ScreenLayer, SOverlay)
			.Visibility(EVisibility::SelfHitTestInvisible)
		]
		+ SOverlay::Slot(40).Expose(ModalSlot)
		[
			SNullWidget::NullWidget
		]
		+ SOverlay::Slot(90).Expose(VeilSlot)
		[
			SNullWidget::NullWidget
		]
	];
	Layers->SetVisibility(EVisibility::SelfHitTestInvisible);
	// Notice (95) and the software pointer (100) are painted by OnPaint above every slot.
}

void SDragonUIRoot::SetHud(const TSharedRef<SWidget>& Hud)
{
	if (HudSlot) HudSlot->AttachWidget(Hud);
}

void SDragonUIRoot::AddScreen(const TSharedRef<SDragonScreen>& Screen)
{
	if (!ScreenLayer.IsValid() || Screens.Contains(Screen)) return;
	Screens.Add(Screen);
	ScreenLayer->AddSlot()
	[
		Screen
	];
}

void SDragonUIRoot::RemoveScreen(const TSharedRef<SDragonScreen>& Screen)
{
	if (!ScreenLayer.IsValid()) return;
	ScreenLayer->RemoveSlot(StaticCastSharedRef<SWidget>(Screen));
	Screens.Remove(Screen);
	if (TopScreen.Pin() == Screen) TopScreen.Reset();
}

void SDragonUIRoot::SetTopScreen(const TSharedPtr<SDragonScreen>& Top)
{
	TopScreen = Top;
	// Only the top screen takes input; the others stay drawn (HitTestInvisible) for the crossfade
	// until Tick collapses them.
	for (const TSharedRef<SDragonScreen>& S : Screens)
	{
		const EVisibility V = (Top.IsValid() && S == Top.ToSharedRef()) ? EVisibility::Visible : EVisibility::HitTestInvisible;
		if (S->GetVisibility() != V) S->SetVisibility(V);
	}
}

void SDragonUIRoot::SetModal(const TSharedPtr<SWidget>& Modal)
{
	if (ModalSlot) ModalSlot->AttachWidget(Modal.IsValid() ? Modal.ToSharedRef() : SNullWidget::NullWidget);
}

void SDragonUIRoot::SetVeil(const TSharedPtr<SWidget>& Veil)
{
	if (VeilSlot) VeilSlot->AttachWidget(Veil.IsValid() ? Veil.ToSharedRef() : SNullWidget::NullWidget);
}

void SDragonUIRoot::SetScrim(float Presence, bool bBlur)
{
	ScrimPresence = FMath::Clamp(Presence, 0.f, 1.f);
	bScrimBlur = bBlur;
	// Collapsed at zero: no blur pass at all while flying (-Bench and AutoShot 40-44 pay nothing).
	const EVisibility V = ScrimPresence > 0.001f ? EVisibility::HitTestInvisible : EVisibility::Collapsed;
	if (ScrimWidget.IsValid() && ScrimWidget->GetVisibility() != V) ScrimWidget->SetVisibility(V);
}

float SDragonUIRoot::GetBlurStrength() const
{
	static FDragonTuned Strength(TEXT("Screen.BlurStrength"), 8.f);
	if (!bScrimBlur || IsLowQuality()) return 0.f;
	return Strength.Get() * ScrimPresence;
}

FSlateColor SDragonUIRoot::GetScrimColor() const
{
	static FDragonTuned LowBoost(TEXT("Screen.ScrimLowQualityBoost"), 1.25f);
	const float Boost = (bScrimBlur && IsLowQuality()) ? LowBoost.Get() : 1.f;
	FLinearColor C = FDragonUIStyle::Color(EDragonColor::Scrim);
	C.A = FMath::Clamp(C.A * Boost, 0.f, 1.f) * ScrimPresence;
	return FSlateColor(C);
}

void SDragonUIRoot::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SCompoundWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	const TSharedPtr<SDragonScreen> Top = TopScreen.Pin();
	const bool bTopSettled = Top.IsValid() && !Top->IsAnimating() && Top->GetPresence() >= 0.999f;
	for (const TSharedRef<SDragonScreen>& S : Screens)
	{
		EVisibility V = EVisibility::HitTestInvisible;
		if (Top.IsValid() && S == Top.ToSharedRef()) V = EVisibility::Visible;
		// A covered screen keeps its state but stops drawing once the screen over it has fully
		// arrived; exiting screens are still animating and stay drawn until the subsystem drops them.
		else if (bTopSettled && !S->IsAnimating()) V = EVisibility::Collapsed;
		if (S->GetVisibility() != V) S->SetVisibility(V);
	}
}

void SDragonUIRoot::Back()
{
	UDragonUISubsystem* UI = Owner.Get();
	const TSharedPtr<SDragonScreen> Top = UI ? UI->GetTopWidget() : nullptr;
	if (!UI || !Top.IsValid()) return;
	// Boot and the title's stage A have no Back of their own (HandleBack swallows it): no sound there.
	if (Top->WantsPointer()) DragonWidgets::Sound(EUiSfx::Back);
	if (!Top->HandleBack()) UI->Pop();
}

FReply SDragonUIRoot::OnPreviewKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	UDragonUISubsystem* UI = Owner.Get();
	if (!UI) return FReply::Unhandled();
	const FDragonActions& Act = FDragonActions::Get();
	// The rebind capture owns the next key (the preprocessor consumes it before Slate routes it).
	if (Act.IsCapturing()) return FReply::Unhandled();

	const FKey Key = InKeyEvent.GetKey();
	const bool bRepeat = InKeyEvent.IsRepeat();

	// Report (F8) and the dev keys: with a screen up the controller receives no keys (UIOnly), so the
	// root hands them over. Dev keys keep their C34 rule (non-Shipping, not in Saga mode).
	const bool bReport = Act.Matches(Key, EDragonAction::Report);
	const bool bDev = Act.Matches(Key, EDragonAction::DevQuality) || Act.Matches(Key, EDragonAction::DevTime)
		|| Act.Matches(Key, EDragonAction::DevWeather) || Act.Matches(Key, EDragonAction::DevRes);
	if (bReport || bDev)
	{
		ADragonPlayerController* PC = PlayerControllerOf(UI);
		if (PC && (bReport || FDragonUIFlow::AreDevKeysAllowed(PC)))
		{
			if (!bRepeat) PC->OnUiPassthroughKey(Key);
			return FReply::Handled();
		}
	}

	// The veil swallows everything; the modal handles its own keys (it has focus).
	if (UI->IsVeiled()) return FReply::Handled();
	if (UI->IsModalOpen()) return FReply::Unhandled();
	const TSharedPtr<SDragonScreen> Top = UI->GetTopWidget();
	if (!Top.IsValid()) return FReply::Unhandled();

	// While typing, printable keys and Backspace are text, never shortcuts (Esc still backs out).
	const bool bTyping = IsTextEditing() && (InKeyEvent.GetCharacter() >= 32 || Key == EKeys::BackSpace || Key == EKeys::Delete);

	// Back / Pause: the screen first (a sub-page closes), else the screen closes.
	if (!bTyping && (DragonWidgets::IsBack(InKeyEvent) || Act.Matches(Key, EDragonAction::Pause)))
	{
		if (!bRepeat) Back();
		return FReply::Handled();   // a held Esc must not pop the whole stack
	}

	// Chart inside the hub: closes the hub from the Chart tab, else switches to it.
	if (!bTyping && Top->GetScreenId() == EDragonScreen::Hub && Act.Matches(Key, EDragonAction::Chart))
	{
		if (!bRepeat)
		{
			const TSharedPtr<SDragonHub> Hub = StaticCastSharedPtr<SDragonHub>(Top);
			if (Hub->GetActiveTab() == EDragonHubTab::Chart)
			{
				DragonWidgets::Sound(EUiSfx::Back);
				UI->Pop();
			}
			else Hub->ShowTab(EDragonHubTab::Chart);
		}
		return FReply::Handled();
	}

	// Controls reference (F1, /): a toggle, as it was before the Slate UI. On Settings ▸ Controls it
	// closes what it opened; anywhere else with a pointer it goes there.
	if (!bTyping && Act.Matches(Key, EDragonAction::ControlsRef) && Top->WantsPointer())
	{
		if (!bRepeat)
		{
			if (IsOnControls(Top))
			{
				DragonWidgets::Sound(EUiSfx::Back);
				UI->Pop();
			}
			else if (Top->GetScreenId() == EDragonScreen::Hub) UI->OpenHub(EDragonHubTab::Settings, FName(TEXT("controls")));
			else
			{
				// Pushing Settings over Settings re-targets it (new args, no second copy).
				FDragonScreenArgs Args;
				Args.Category = EDragonSettingsCategory::Controls;
				Args.Page = FName(TEXT("controls"));
				Args.bFromFrontEnd = !UI->IsOpen(EDragonScreen::Hub);
				UI->Push(EDragonScreen::Settings, Args);
			}
		}
		return FReply::Handled();
	}

	// In the game's hub, the flight keys that open a page keep working (parity with the old menus):
	// T toggles Journey ▸ Sky & Time (Open Skies, non-Shipping: ROADMAP C34), F6 cycles the HUD.
	if (!bTyping && UI->IsOpen(EDragonScreen::Hub))
	{
		if (Act.Matches(Key, EDragonAction::SkyTime))
		{
			ADragonPlayerController* PC = PlayerControllerOf(UI);
			if (!PC || !FDragonUIFlow::AreDevKeysAllowed(PC)) return FReply::Unhandled();
			if (!bRepeat)
			{
				const TSharedPtr<SDragonHub> Hub = Top->GetScreenId() == EDragonScreen::Hub ? StaticCastSharedPtr<SDragonHub>(Top) : nullptr;
				const TSharedPtr<SDragonJourneyPage> Journey = (Hub.IsValid() && Hub->GetActiveTab() == EDragonHubTab::Journey)
					? StaticCastSharedPtr<SDragonJourneyPage>(Hub->GetPage(EDragonHubTab::Journey)) : nullptr;
				if (Journey.IsValid() && Journey->GetSubPage() == FName(TEXT("skytime")))
				{
					DragonWidgets::Sound(EUiSfx::Back);
					UI->Pop();
				}
				else UI->OpenHub(EDragonHubTab::Journey, FName(TEXT("skytime")));
			}
			return FReply::Handled();
		}
		if (Act.Matches(Key, EDragonAction::HudCycle))
		{
			if (!bRepeat) UI->CycleHudMode();
			return FReply::Handled();
		}
	}

	return FReply::Unhandled();
}

FReply SDragonUIRoot::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	// Screens handle their own right click; this catches one that bubbled up from a widget that
	// did not (the same rule: RMB = Back).
	UDragonUISubsystem* UI = Owner.Get();
	if (UI && MouseEvent.GetEffectingButton() == EKeys::RightMouseButton && !UI->IsModalOpen() && !UI->IsVeiled() && UI->GetTopWidget().IsValid())
	{
		Back();
		return FReply::Handled();
	}
	return FReply::Unhandled();
}

FCursorReply SDragonUIRoot::OnCursorQuery(const FGeometry& MyGeometry, const FPointerEvent& CursorEvent) const
{
	const UDragonUISubsystem* UI = Owner.Get();
	if (!UI || UI->IsFlying()) return FCursorReply::Unhandled();
	const TSharedPtr<SDragonScreen> Top = UI->GetTopWidget();
	const bool bPointerScreen = UI->IsModalOpen() || (Top.IsValid() && Top->WantsPointer() && !UI->IsVeiled());
	// SYS_UI §12.3: the cursor shows only for keyboard+mouse on a screen that wants it; under
	// -GamePointer the software arrow (OnPaint) stands in for it.
	if (!bPointerScreen || UI->GetDevice() == EUiInputDevice::Gamepad || FDragonPointerBridge::Get().Mode() == FDragonPointerBridge::EMode::GamePointer)
	{
		return FCursorReply::Cursor(EMouseCursor::None);
	}
	return FCursorReply::Unhandled();
}

int32 SDragonUIRoot::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	// Window capture (AutoShot ui_*) trusts the pixels only if this ran in the last two frames.
	LastPaintFrame = GFrameCounter;
	int32 Layer = SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle, bParentEnabled);

	const UDragonUISubsystem* UI = Owner.Get();
	if (!UI) return Layer;

	// The report notice over menus (FHudNotice draws it while flying).
	const bool bOverMenus = !UI->IsFlying();
	const FString Notice = bOverMenus ? DragonReport::Notice() : FString();
	// The arrow's screen position through this widget's own geometry: the root sits under the game
	// layer's DPI scaler (the short-side curve times the UI scale), so SViewport units would put it
	// off its hot spot at any scale but 1 (1440p, 4K, UI scale 80-150 %).
	FVector2D PointerScreen = FVector2D::ZeroVector;
	const bool bPointer = !UI->IsFlying() && UI->GetDevice() == EUiInputDevice::KeyboardMouse && FDragonPointerBridge::Get().GetSoftwarePointerScreen(PointerScreen);
	const FVector2D Pointer = bPointer ? FVector2D(AllottedGeometry.AbsoluteToLocal(PointerScreen)) : FVector2D::ZeroVector;
	if (Notice.IsEmpty() && !bPointer) return Layer;

	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, Layer + 1, InWidgetStyle);
	if (!Notice.IsEmpty())
	{
		static FDragonTuned NoticeY(TEXT("Screen.NoticeY"), 0.1f);
		P.Txt(Notice, P.W() * 0.5f, P.H() * NoticeY.Get(), EDragonType::BodyStrong, FDragonUIStyle::Color(EDragonColor::Bronze), 0.5f, EDragonTextFx::Outline);
	}
	if (bPointer)
	{
		P.NextLayer();
		// ADragonHUD::DrawPointer's arrow, in local units: a dark outline a size larger, then the light
		// fill, the tip exactly on the hot spot.
		auto Arrow = [&P, &Pointer](float S, const FVector2D& Offset, const FLinearColor& C)
		{
			const FVector2D Tip = Pointer + Offset;
			const FVector2D B = Tip + FVector2D(0.0, 19.0) * S;
			const FVector2D Cc = Tip + FVector2D(5.0, 14.5) * S;
			const FVector2D D = Tip + FVector2D(13.5, 13.5) * S;
			const FVector2D Tri[6] = { Tip, B, Cc, Tip, Cc, D };
			P.Tris(MakeArrayView(Tri, 6), C);
		};
		Arrow(1.25f, FVector2D(-1.5, -2.5), FLinearColor(0.f, 0.f, 0.f, 0.75f));
		P.NextLayer();
		Arrow(1.f, FVector2D::ZeroVector, FLinearColor(0.96f, 0.94f, 0.90f, 1.f));
	}
	return FMath::Max(Layer, P.EndLayer());
}
