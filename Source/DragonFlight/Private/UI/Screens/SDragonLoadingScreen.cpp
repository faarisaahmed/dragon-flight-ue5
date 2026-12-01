#include "UI/Screens/SDragonLoadingScreen.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIData.h"
#include "UI/Widgets/SDragonKnot.h"
#include "DragonIds.h"
#include "Framework/Application/SlateApplication.h"
#include "Fonts/FontMeasure.h"
#include "Rendering/DrawElements.h"
#include "Rendering/SlateRenderer.h"
#include "HAL/PlatformTime.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SSpacer.h"

// The boot look, shared by the MoviePlayer (loading thread) and the in-game Boot screen. Text is
// painted with FSlateDrawElement from copies made in Construct: on the loading thread nothing may
// reach FDragonUIStyle (lazy fonts) or any UObject.

namespace
{
	constexpr float KnotPx = 64.f;
	constexpr float KnotRow = 0.40f;          // the knot's row: 40 % down the free height
	constexpr float ProverbMaxW = 760.f;      // ~68 characters of 24 px italic (round 1, item 20)
	constexpr float ProverbOneLineW = 520.f;  // longer than this, the proverb is set as two balanced lines

	float Measure(const FString& S, const FSlateFontInfo& Font)
	{
		if (S.IsEmpty() || !FSlateApplication::IsInitialized()) return 0.f;
		const TSharedRef<FSlateFontMeasure> M = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
		return (float)M->Measure(S, Font).X;
	}

	/**
	 * Two lines at most (a proverb is a breath, never a paragraph). A proverb wider than
	 * ProverbOneLineW breaks at the word that best balances the two lines, so the eye gets two
	 * measured lines rather than one 820 px run or a long line and an orphan.
	 */
	void WrapTwo(const FString& Text, const FSlateFontInfo& Font, float MaxW, TArray<FString>& OutLines, TArray<float>& OutWidths)
	{
		TArray<FString> Words;
		Text.ParseIntoArrayWS(Words);
		if (Words.Num() > 1 && Measure(Text, Font) > ProverbOneLineW)
		{
			int32 Best = -1;
			float BestDiff = TNumericLimits<float>::Max();
			for (int32 Cut = 1; Cut < Words.Num(); ++Cut)
			{
				const FString A = FString::Join(TArrayView<const FString>(Words.GetData(), Cut), TEXT(" "));
				const FString B = FString::Join(TArrayView<const FString>(Words.GetData() + Cut, Words.Num() - Cut), TEXT(" "));
				const float WA = Measure(A, Font), WB = Measure(B, Font);
				if (WA > MaxW || WB > MaxW) continue;
				// Prefer the first line a little longer than the second (a gentle inverted pyramid).
				const float Diff = FMath::Abs(WA - WB * 1.08f);
				if (Diff < BestDiff) { BestDiff = Diff; Best = Cut; }
			}
			if (Best > 0)
			{
				OutLines.Add(FString::Join(TArrayView<const FString>(Words.GetData(), Best), TEXT(" ")));
				OutLines.Add(FString::Join(TArrayView<const FString>(Words.GetData() + Best, Words.Num() - Best), TEXT(" ")));
				for (const FString& L : OutLines) OutWidths.Add(Measure(L, Font));
				return;
			}
		}
		FString Line;
		for (int32 i = 0; i < Words.Num(); ++i)
		{
			const FString Try = Line.IsEmpty() ? Words[i] : Line + TEXT(" ") + Words[i];
			if (!Line.IsEmpty() && OutLines.Num() == 0 && Measure(Try, Font) > MaxW)
			{
				OutLines.Add(Line);
				Line = Words[i];
			}
			else
			{
				Line = Try;
			}
		}
		if (!Line.IsEmpty()) OutLines.Add(Line);
		for (const FString& L : OutLines) OutWidths.Add(Measure(L, Font));
	}

	float Ease(float T)
	{
		T = FMath::Clamp(T, 0.f, 1.f);
		const float U = 1.f - T;
		return 1.f - U * U * U * U;
	}
}

void SDragonLoadingScreen::Construct(const FArguments& InArgs)
{
	bTuning = InArgs._bTuning;
	ForceVolatile(true);
	BornAt = FPlatformTime::Seconds();

	NightColor = FDragonUIStyle::Color(EDragonColor::Night);
	MistColor = FDragonUIStyle::Color(EDragonColor::Mist);
	FaintColor = FDragonUIStyle::Color(EDragonColor::Faint);
	BronzeColor = FDragonUIStyle::Color(EDragonColor::Bronze);
	BronzeDimColor = FDragonUIStyle::Color(EDragonColor::BronzeDim);
	WhiteBrush = *FDragonUIStyle::White();

	ProverbFont = FDragonUIStyle::Font(EDragonType::ProseItalic, 24.f);
	TipFont = FDragonUIStyle::Font(EDragonType::Small);
	TuningFont = FDragonUIStyle::Font(EDragonType::Small);
	TipLabelFont = FDragonUIStyle::Font(EDragonType::Eyebrow);
	ProverbLineH = 24.f * FDragonUIStyle::TypeSpec(EDragonType::ProseItalic).LineHeight * FDragonUIStyle::TextScale();

	WrapTwo(FDragonUIData::Proverb(InArgs._Seed).ToString(), ProverbFont, ProverbMaxW, ProverbLines, ProverbWidths);
	TipText = FDragonUIData::Tip(InArgs._Seed).ToString();
	TipLabel = FDragonUIStyle::Cased(EDragonType::Eyebrow, FDragonStrings::Get(TEXT("ui.fe.boot.tip")).ToString());
	TuningText = FDragonStrings::Get(TEXT("ui.fe.boot.tuning")).ToString();
	TipWidth = Measure(TipText, TipFont);
	TipLabelWidth = Measure(TipLabel, TipLabelFont);
	TuningWidth = Measure(TuningText, TuningFont);

	// The children (the knot) fade with SetFade through the compound widget's own tint.
	SetColorAndOpacity(TAttribute<FLinearColor>::CreateSP(this, &SDragonLoadingScreen::GetChildTint));

	ChildSlot
	[
		SNew(SVerticalBox)
		+ SVerticalBox::Slot().FillHeight(KnotRow)[SNew(SSpacer)]
		+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Center)
		[
			SNew(SBox).WidthOverride(KnotPx).HeightOverride(KnotPx)
			[
				SNew(SDragonKnot)
				.Px(KnotPx)
				.Mode(bTuning ? SDragonKnot::EMode::Spin : SDragonKnot::EMode::Weave)
				.Color(EDragonColor::Bronze)
				.bLoadingThreadSafe(true)
			]
		]
		+ SVerticalBox::Slot().FillHeight(1.f - KnotRow)[SNew(SSpacer)]
	];
}

int32 SDragonLoadingScreen::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	const FVector2f Size = AllottedGeometry.GetLocalSize();
	const float W = Size.X, H = Size.Y;
	const float A = FMath::Clamp(Fade, 0.f, 1.f) * InWidgetStyle.GetColorAndOpacityTint().A;
	const double Age = FPlatformTime::Seconds() - BornAt;

	auto Box = [&](float X, float Y, float BW, float BH, FLinearColor C, int32 Layer)
	{
		C.A *= A;
		FSlateDrawElement::MakeBox(OutDrawElements, Layer, AllottedGeometry.ToPaintGeometry(FVector2f(BW, BH), FSlateLayoutTransform(FVector2f(X, Y))), &WhiteBrush, ESlateDrawEffect::None, C);
	};
	auto Text = [&](const FString& S, float X, float Y, const FSlateFontInfo& Font, FLinearColor C, float TextW, int32 Layer)
	{
		if (S.IsEmpty()) return;
		C.A *= A;
		FSlateDrawElement::MakeText(OutDrawElements, Layer, AllottedGeometry.ToPaintGeometry(FVector2f(TextW + 4.f, 64.f), FSlateLayoutTransform(FVector2f(X, Y))), S, Font, ESlateDrawEffect::None, C);
	};

	// Night, edge to edge: under the MoviePlayer nothing else is drawn.
	Box(0.f, 0.f, W, H, NightColor, LayerId);
	const int32 TextLayer = LayerId + 1;

	// Matches the vertical box in Construct: the knot's centre.
	const float KnotCY = KnotRow * (H - KnotPx) + KnotPx * 0.5f;
	float Y = KnotCY + KnotPx * 0.5f + 28.f;

	if (bTuning)
	{
		Text(TuningText, (W - TuningWidth) * 0.5f, Y, TuningFont, MistColor, TuningWidth, TextLayer);
		Y += 44.f;
	}

	// The proverb arrives after the knot has started weaving: a beat of silence first.
	const float ProverbA = Ease((float)(Age - 0.35) / 0.6f);
	for (int32 i = 0; i < ProverbLines.Num(); ++i)
	{
		FLinearColor C = MistColor;
		C.A *= ProverbA;
		Text(ProverbLines[i], (W - ProverbWidths[i]) * 0.5f, Y + i * ProverbLineH + (1.f - ProverbA) * 6.f, ProverbFont, C, ProverbWidths[i], TextLayer);
	}

	// The foot: a short rule each side of a small diamond, "TIP", and the tip itself.
	const float TipA = Ease((float)(Age - 0.9) / 0.6f);
	const float FootY = H - 112.f;
	const float RuleW = 96.f;
	const float Gap = 14.f;
	FLinearColor Rule = BronzeDimColor;
	Rule.A *= TipA;
	Box(W * 0.5f - Gap - RuleW, FootY, RuleW, 1.f, Rule, LayerId);
	Box(W * 0.5f + Gap, FootY, RuleW, 1.f, Rule, LayerId);
	// A 6 px diamond: a square box turned 45 degrees about its centre.
	{
		FLinearColor C = BronzeColor;
		C.A *= A * TipA;
		const float D = 6.f;
		const FPaintGeometry Geo = AllottedGeometry.ToPaintGeometry(FVector2f(D, D), FSlateLayoutTransform(FVector2f(W * 0.5f - D * 0.5f, FootY + 0.5f - D * 0.5f)),
			FSlateRenderTransform(FQuat2f(FMath::DegreesToRadians(45.f))), FVector2f(0.5f, 0.5f));
		FSlateDrawElement::MakeBox(OutDrawElements, LayerId, Geo, &WhiteBrush, ESlateDrawEffect::None, C);
	}
	if (!TipText.IsEmpty())
	{
		FLinearColor LabelC = BronzeColor;
		LabelC.A *= TipA;
		FLinearColor TipC = FaintColor;
		TipC.A *= TipA;
		const float Spacing = 12.f;
		const float Total = TipLabelWidth + Spacing + TipWidth;
		const float X0 = (W - Total) * 0.5f;
		Text(TipLabel, X0, FootY + 22.f, TipLabelFont, LabelC, TipLabelWidth, TextLayer);
		Text(TipText, X0 + TipLabelWidth + Spacing, FootY + 20.f, TipFont, TipC, TipWidth, TextLayer);
	}

	return SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, TextLayer + 1, InWidgetStyle, bParentEnabled);
}
