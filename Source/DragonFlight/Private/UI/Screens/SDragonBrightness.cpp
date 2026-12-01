#include "UI/Screens/SDragonSettingsPage.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonButton.h"
#include "UI/Widgets/SDragonSlider.h"
#include "UI/Widgets/SDragonText.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"

// Brightness calibration (SYS_UI §4.2): three knots on Night at 1 %, 5 % and 12 % luminance above
// it; the player moves the exposure bias until the faintest is only just visible.
//
// The knots are UI pixels, drawn after tone mapping, so the bias cannot reach them the way it
// reaches the world. They are drawn as the world's darks would be: each knot's luminance is
// multiplied by 2^EV, the same scaling the auto-exposure bias applies to the scene (the bias is in
// stops). The world behind the panel previews the real bias live while the slider moves
// (FDragonSettingsApply, without saving); releasing the slider saves it.

namespace
{
	constexpr float CardH = 300.f;          // the calibration field at the top of the sub-page
	constexpr float CardMaxW = 900.f;
	constexpr float KnotPx = 92.f;
	const float KnotLuminance[3] = { 0.01f, 0.05f, 0.12f };

	FText Str(const TCHAR* Key)
	{
		return FDragonStrings::Get(FName(Key));
	}

	UWorld* BrightWorld()
	{
		return (GEngine && GEngine->GameViewport) ? GEngine->GameViewport->GetWorld() : nullptr;
	}

	FText SignedEV(float EV)
	{
		const float R = FMath::RoundToFloat(EV * 10.f) / 10.f;
		const FString N = FMath::IsNearlyZero(R) ? FString(TEXT("0.0")) : FString::Printf(TEXT("%+.1f"), R);
		FFormatNamedArguments A;
		A.Add(TEXT("n"), FText::FromString(N));
		return FDragonStrings::Format(TEXT("ui.set.fmt.ev"), A);
	}
}

void SDragonBrightness::Construct(const FArguments& InArgs)
{
	OnDone = InArgs._OnDone;

	ChildSlot
	[
		SNew(SVerticalBox)
		// The field itself is painted in OnPaint over this space.
		+ SVerticalBox::Slot()
		.AutoHeight()
		[
			SNew(SBox).HeightOverride(CardH)
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Center)
		.Padding(0.f, 26.f, 0.f, 0.f)
		[
			SNew(SDragonText)
			.Text(Str(TEXT("ui.set.bright.help")))
			.Type(EDragonType::BodyStrong)
			.Color(EDragonColor::Frost)
			.Justify(ETextJustify::Center)
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Center)
		.Padding(0.f, 6.f, 0.f, 0.f)
		[
			SNew(SDragonText)
			.Text(Str(TEXT("ui.set.bright.sub")))
			.Type(EDragonType::Small)
			.Color(EDragonColor::Mist)
			.Justify(ETextJustify::Center)
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Center)
		.Padding(0.f, 28.f, 0.f, 0.f)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			.Padding(0.f, 0.f, 22.f, 0.f)
			[
				SNew(SDragonText).Text(Str(TEXT("ui.set.bright.ev"))).Type(EDragonType::Body).Color(EDragonColor::Mist)
			]
			+ SHorizontalBox::Slot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			[
				SAssignNew(Slider, SDragonSlider)
				.Min(-1.f)
				.Max(1.f)
				.Step(0.05f)            // 0.1 EV a press (the range is 2 EV)
				.FineStep(0.01f)        // 0.02 EV with the fine modifier
				.Width(420.f)
				.Value_Lambda([this]() { return CurrentEV(); })
				.Format_Lambda([](float V) { return SignedEV(V); })
				.OnChanged_Lambda([this](float V) { Preview(V); })
				.OnCommitted_Lambda([this](float V) { Commit(V); })
			]
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Center)
		.Padding(0.f, 34.f, 0.f, 0.f)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot()
			.AutoWidth()
			.Padding(0.f, 0.f, FDragonUIStyle::Space(EDragonSpace::S), 0.f)
			[
				SNew(SDragonButton)
				.Text(Str(TEXT("ui.set.bright.reset")))
				.Style(EDragonButtonStyle::Primary)
				.MinWidth(168.f)
				.Height(48.f)
				.OnClicked_Lambda([this]() { Commit(0.f); })
			]
			+ SHorizontalBox::Slot()
			.AutoWidth()
			[
				SNew(SDragonButton)
				.Text(Str(TEXT("ui.set.bright.done")))
				.Style(EDragonButtonStyle::Primary)
				.MinWidth(168.f)
				.Height(48.f)
				.OnClicked_Lambda([this]()
				{
					// Calibrated once: the main menu stops offering it on start-up.
					if (!FDragonUISettings::Get().bBrightnessCalibrated)
						FDragonUISettings::Edit(EDragonSettingsGroup::Display, [](FDragonUISettings& S) { S.bBrightnessCalibrated = true; });
					OnDone.ExecuteIfBound();
				})
			]
		]
	];
}

TSharedPtr<SWidget> SDragonBrightness::GetInitialFocus() const
{
	return Slider;
}

float SDragonBrightness::CurrentEV() const
{
	return LiveEV.IsSet() ? LiveEV.GetValue() : FDragonUISettings::Get().BrightnessEV;
}

void SDragonBrightness::Preview(float EV)
{
	LiveEV = EV;
	// The world shows it now; nothing is saved until the slider lets go.
	FDragonUISettings Copy = FDragonUISettings::Get();
	Copy.BrightnessEV = EV;
	FDragonSettingsApply::Apply(Copy, EDragonSettingsGroup::Display, BrightWorld());
	DragonWidgets::Animate(*this, 0.05f);
}

void SDragonBrightness::Commit(float EV)
{
	LiveEV.Reset();
	FDragonUISettings::Edit(EDragonSettingsGroup::Display, [EV](FDragonUISettings& S) { S.BrightnessEV = FMath::Clamp(EV, -1.f, 1.f); });
	DragonWidgets::Animate(*this, 0.05f);
}

int32 SDragonBrightness::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = FMath::Min(P.W(), CardMaxW);
	const float X0 = (P.W() - W) * 0.5f;

	// The field: Night, opaque, so the judgement is made against the game's own darkest colour and
	// not against whatever the blurred world happens to show behind the glass.
	const FLinearColor Night = FDragonUIStyle::Color(EDragonColor::Night);
	P.Rect(X0, 0.f, W, CardH, FLinearColor(Night.R, Night.G, Night.B, 1.f));
	const FLinearColor Edge = FDragonUIStyle::Color(EDragonColor::BronzeDim, 0.6f);
	P.Line(X0, 0.5f, X0 + W, 0.5f, Edge);
	P.Line(X0, CardH - 0.5f, X0 + W, CardH - 0.5f, Edge);
	P.Line(X0 + 0.5f, 0.f, X0 + 0.5f, CardH, Edge);
	P.Line(X0 + W - 0.5f, 0.f, X0 + W - 0.5f, CardH, Edge);
	P.NextLayer();

	// Three knots, faintest on the left, at the scene's 2^EV.
	const float Gain = FMath::Pow(2.f, CurrentEV());
	for (int32 i = 0; i < 3; ++i)
	{
		const float L = FMath::Clamp(KnotLuminance[i] * Gain, 0.f, 1.f);
		P.Knot(X0 + W * (0.25f + 0.25f * i), CardH * 0.5f, KnotPx, FLinearColor(Night.R + L, Night.G + L, Night.B + L, 1.f));
	}
	const int32 Painted = P.EndLayer();
	return FMath::Max(Painted, SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, Painted + 1, InWidgetStyle, bParentEnabled));
}
