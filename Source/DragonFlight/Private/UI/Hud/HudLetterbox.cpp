#include "UI/Hud/DragonHudModules.h"

#include "DragonIds.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

void FHudLetterbox::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned LetterboxH(TEXT("Letterbox.H"), 0.11f);
	static FDragonTuned SkipR(TEXT("Skip.R"), 14.f);

	const FUiCinemaView& Cv = Ctx.F().Cinema;
	if (!Cv.bScene) return;
	const float W = (float)Ctx.Size.X, H = (float)Ctx.Size.Y;

	// The bars: 11 % of H each, slid in by the scene director's 0..1 (a fade under Reduce Motion).
	const float L01 = FMath::Clamp(Cv.Letterbox01, 0.f, 1.f);
	const float BarH = LetterboxH.Get() * H;
	if (FDragonUIStyle::IsReducedMotion())
	{
		if (L01 > 0.003f)
		{
			P.Rect(0.f, 0.f, W, BarH, FLinearColor(0.f, 0.f, 0.f, L01));
			P.Rect(0.f, H - BarH, W, BarH, FLinearColor(0.f, 0.f, 0.f, L01));
		}
	}
	else if (BarH * L01 > 0.5f)
	{
		P.Rect(0.f, 0.f, W, BarH * L01, FLinearColor::Black);
		P.Rect(0.f, H - BarH * L01, W, BarH * L01, FLinearColor::Black);
	}

	// Hold to skip: the 24-segment ring filling Ember, bottom right on the bar (as the canvas had it).
	if (Cv.bSkipPrompt)
	{
		P.NextLayer();
		const float R = SkipR.Get();
		const float CX = Ctx.FromRight(1850.f), CY = Ctx.FromBottom(1020.f);
		const float Fill = FMath::Clamp(Cv.SkipHold01, 0.f, 1.f);
		const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
		const FLinearColor Faint = FDragonUIStyle::Color(EDragonColor::Faint);
		constexpr int32 Segments = 24;
		for (int32 k = 0; k < Segments; ++k)
		{
			const float A0 = -UE_HALF_PI + k / (float)Segments * 2.f * UE_PI;
			const float A1 = -UE_HALF_PI + (k + 0.78f) / (float)Segments * 2.f * UE_PI;
			P.Arc(CX, CY, R, A0, A1, (k + 0.5f) / Segments <= Fill ? Ember : Faint, 2.f, 2);
		}
		// On a pad the button sits inside the ring (on a keyboard the line names the hold).
		const FDragonInputPreprocessor* Pre = FDragonInputPreprocessor::Get();
		if (Pre && Pre->GetGlyphDevice() == EUiInputDevice::Gamepad)
			P.Glyph(EDragonAction::MenuAccept, CX, CY - R * 0.6f, R * 1.2f, FDragonUIStyle::Color(EDragonColor::Frost), 0.5f);
		static const FName SkipKey(TEXT("ui.scene.skip"));
		const FText Skip = FDragonStrings::Get(SkipKey);
		P.Txt(Skip.ToString(), CX - R - 12.f, CY - 8.f, EDragonType::Eyebrow, FDragonUIStyle::Color(EDragonColor::Mist), 1.f);
	}

	// The scene's fade to black, over everything the scene shows.
	if (Cv.Fade01 > 0.001f)
	{
		P.NextLayer();
		P.Rect(0.f, 0.f, W, H, FLinearColor(0.f, 0.f, 0.f, FMath::Clamp(Cv.Fade01, 0.f, 1.f)));
	}
}
