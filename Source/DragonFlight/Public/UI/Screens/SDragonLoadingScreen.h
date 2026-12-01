#pragma once

#include "CoreMinimal.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Styling/SlateBrush.h"
#include "Fonts/SlateFontInfo.h"

/**
 * The boot veil's look (SYS_UI §3.1), shared by the MoviePlayer loading screen and the in-game Boot
 * screen (SDragonBootScreen hosts one):
 *
 *   Night background; the knot (64 px) weaving in the centre (2.4 s stroke-reveal loop); a proverb
 *   in ProseItalic 24 Mist, two lines at most; at the bottom, short rules either side and a tip in
 *   Small Faint; while the first-run hardware benchmark runs, "Tuning for this machine…" under the
 *   knot with the knot spinning instead. No percentage bar (load time is unknown).
 *
 * LOADING-THREAD SAFE when used by the MoviePlayer: everything (texts, fonts, brushes) is copied in
 * Construct; Tick and OnPaint touch no UObject and no game state. Fonts are FSlateFontInfo copies of
 * the composite fonts (already created on the game thread by FDragonUIStyle).
 */
class DRAGONFLIGHT_API SDragonLoadingScreen : public SCompoundWidget
{
public:
	SLATE_BEGIN_ARGS(SDragonLoadingScreen) : _bTuning(false), _Seed(0) {}
		SLATE_ARGUMENT(bool, bTuning)
		SLATE_ARGUMENT(int32, Seed)
	SLATE_END_ARGS()

	void Construct(const FArguments& InArgs);
	/** 0..1 fade (the in-game twin fades out into the title). */
	void SetFade(float Alpha01) { Fade = Alpha01; }

	virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
		FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override;

private:
	FLinearColor GetChildTint() const { return FLinearColor(1.f, 1.f, 1.f, Fade); }

	float Fade = 1.f;
	FLinearColor NightColor;

	// Copies taken in Construct on the game thread: nothing below touches a UObject or
	// FDragonUIStyle afterwards, so the MoviePlayer's loading thread may paint it.
	FSlateFontInfo ProverbFont, TipFont, TuningFont, TipLabelFont;
	FLinearColor MistColor, FaintColor, BronzeColor, BronzeDimColor;
	FSlateBrush WhiteBrush;
	TArray<FString> ProverbLines;
	TArray<float> ProverbWidths;
	FString TipText, TipLabel, TuningText;
	float TipWidth = 0.f, TipLabelWidth = 0.f, TuningWidth = 0.f;
	float ProverbLineH = 34.f;
	bool bTuning = false;
	double BornAt = 0.0;
};
