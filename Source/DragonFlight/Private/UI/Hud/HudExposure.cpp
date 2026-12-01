#include "UI/Hud/DragonHudHunt.h"

#include "DragonIds.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"
#include "UI/Hud/DragonHudModules.h"

// SYS_UI §6.4: how much of him shows, whoever is looking (light x size x motion x cover). Four eye
// shapes on the spark row: closed (hidden), lidded (in shadow), open (seen if watched), open with rays
// (lit). A small flame beside it while he stands in a light's reach: the cue that snuffing lights helps.

namespace
{
	enum class EBand : uint8 { Hidden, Shadowed, Seen, Lit, Count };

	/** Thresholds with a little hysteresis, so a value sitting on a boundary does not flicker the eye. */
	EBand BandFor(float E, EBand Prev)
	{
		constexpr float Edge[3] = { 0.15f, 0.45f, 0.8f };
		constexpr float Hyst = 0.02f;
		int32 B = 0;
		for (int32 i = 0; i < 3; ++i) if (E >= Edge[i]) B = i + 1;
		const int32 P = (int32)Prev;
		if (P < (int32)EBand::Count && B != P)
		{
			// Only move when clear of the edge between the old band and the new one.
			const int32 EdgeIdx = B > P ? B - 1 : B;
			if (FMath::Abs(E - Edge[EdgeIdx]) < Hyst) return Prev;
		}
		return (EBand)B;
	}

	/**
	 * The caption that names the state for 1.6 s after it changes (the hunt.csv "tooltips"). Kept here,
	 * not in the module, because DragonHudHunt.h is the architect's contract and one exposure eye exists.
	 */
	struct FCaption
	{
		EBand Band = EBand::Count;
		double ChangedAt = -1.0;
		FString Label[(int32)EBand::Count];
		bool bLoaded = false;
	};
	FCaption& Caption()
	{
		static FCaption C;
		return C;
	}

	FString Text(const TCHAR* Key, const TCHAR* Fallback)
	{
		const FName K(Key);
		return FDragonStrings::Find(K) ? FDragonStrings::Get(K).ToString() : FString(Fallback);
	}

	void Lid(FDragonPainter& P, float CX, float CY, float W, float Amp, const FLinearColor& C, float Thick)
	{
		constexpr int32 N = 9;
		FVector2D Pts[N];
		for (int32 i = 0; i < N; ++i)
		{
			const float T = i / (float)(N - 1);
			Pts[i] = FVector2D(CX - W * 0.5f + W * T, CY + Amp * FMath::Sin(T * UE_PI));
		}
		P.Lines(TArrayView<const FVector2D>(Pts, N), FDragonUIStyle::Color(EDragonColor::Shadow, C.A * 1.3f), Thick + 2.f);
		P.Lines(TArrayView<const FVector2D>(Pts, N), C, Thick);
	}
}

void FHudExposure::Tick(const FHudCtx& Ctx)
{
	const FUiHuntView& H = Ctx.F().Hunt;
	const bool bShow = H.bActive && H.bShowExposure;
	// Appearing: start from the real value, not from "hidden" (a lit dragon must not first read hidden).
	if (Shown.Value <= 0.f) Smoothed = FMath::Clamp(H.Exposure, 0.f, 1.f);
	Shown.Tick(Ctx.Dt, bShow ? 1.f : 0.f, FDragonUIStyle::Motion(EDragonMotion::HudIn), FDragonUIStyle::Motion(EDragonMotion::HudOut));
	// Eased at 4/s: perception's own sample moves every frame; the eye should only move when he does.
	Smoothed += (FMath::Clamp(H.Exposure, 0.f, 1.f) - Smoothed) * FMath::Min(1.f, 4.f * Ctx.Dt);

	FCaption& Cap = Caption();
	if (!Cap.bLoaded)
	{
		Cap.bLoaded = true;
		Cap.Label[(int32)EBand::Hidden] = Text(TEXT("ui.hunt.exposure.hidden"), TEXT("Hidden"));
		Cap.Label[(int32)EBand::Shadowed] = Text(TEXT("ui.hunt.exposure.shadowed"), TEXT("In shadow"));
		Cap.Label[(int32)EBand::Seen] = Text(TEXT("ui.hunt.exposure.seen"), TEXT("Seen if watched"));
		Cap.Label[(int32)EBand::Lit] = Text(TEXT("ui.hunt.exposure.lit"), TEXT("Lit up"));
	}
	const EBand B = BandFor(Smoothed, Cap.Band);
	if (B != Cap.Band)
	{
		// The first band after the eye appears is named too: that is when a player first meets it.
		Cap.Band = B;
		Cap.ChangedAt = Ctx.Now;
	}
	if (!bShow && Shown.Value <= 0.f) Cap.Band = EBand::Count;
}

void FHudExposure::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	// The spark row of FHudInstruments (same keys and defaults), so the eye sits on its line.
	static FDragonTuned InstrX(TEXT("Instr.X"), 64.f);
	static FDragonTuned BaseY(TEXT("Instr.BaseY"), 1036.f);
	static FDragonTuned InstrH(TEXT("Instr.H"), 150.f);
	static FDragonTuned ExposureX(TEXT("Hunt.ExposureX"), 300.f);
	static FDragonTuned ExposurePx(TEXT("Hunt.ExposurePx"), 30.f);
	static FDragonTuned CaptionS(TEXT("Hunt.ExposureCaptionS"), 1.6f);

	const FUiHuntView& H = Ctx.F().Hunt;
	if (!H.bActive || Shown.Value <= 0.003f) return;
	// IMPL_M2 §6: the instruments' presence, raised to full while it matters.
	float A = Ctx.Alpha(EHudElement::Instruments);
	if (H.bShowExposure) A = 1.f;
	A *= Shown.Value;
	if (A <= 0.003f) return;
	P.PushAlpha(A);

	const float W = ExposurePx.Get();
	const float CX = Ctx.FromLeft(InstrX.Get()) + ExposureX.Get();
	const float CY = Ctx.FromBottom(BaseY.Get()) - InstrH.Get() + 15.f;
	const FCaption& Cap = Caption();
	const EBand B = Cap.Band == EBand::Count ? BandFor(Smoothed, EBand::Count) : Cap.Band;
	const float HH = W * 0.30f;
	const float Th = 1.6f;

	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Amber = FDragonUIStyle::Color(EDragonColor::Amber);
	FLinearColor C = Mist;

	switch (B)
	{
	case EBand::Hidden:
		// Closed: a downward lid and three lashes.
		Lid(P, CX, CY, W, HH * 0.45f, Mist, Th);
		for (int32 k = -1; k <= 1; ++k)
		{
			const float X = CX + k * W * 0.22f;
			const float Y = CY + HH * 0.45f * FMath::Sin((0.5f + k * 0.22f) * UE_PI);
			P.Line(X, Y, X + k * W * 0.05f, Y + W * 0.12f, Mist, 1.2f);
		}
		break;
	case EBand::Shadowed:
		// Lidded: the lower lid, a flat lid line across the top half, a sliver of iris.
		Lid(P, CX, CY, W, HH, Mist, Th);
		Lid(P, CX, CY, W, -HH * 0.3f, Mist, Th);
		P.PushClip(FSlateRect(CX - W, CY - HH * 0.3f + 1.f, CX + W, CY + HH));
		P.Disc(CX, CY, W * 0.16f, Mist, 14);
		P.PopClip();
		break;
	case EBand::Seen:
	case EBand::Lit:
	{
		C = B == EBand::Lit ? Amber : Frost;
		Lid(P, CX, CY, W, HH, C, Th);
		Lid(P, CX, CY, W, -HH, C, Th);
		P.Disc(CX, CY, W * 0.17f, C, 14);
		P.Disc(CX, CY, W * 0.06f, FDragonUIStyle::Color(EDragonColor::Night, 0.9f), 8);
		if (B == EBand::Lit)
		{
			// Five rays fanned over the eye: light falls on him.
			for (int32 k = -2; k <= 2; ++k)
			{
				const float Ang = -UE_HALF_PI + k * FMath::DegreesToRadians(28.f);
				const FVector2D D(FMath::Cos(Ang), FMath::Sin(Ang));
				const FVector2D A0 = FVector2D(CX, CY) + D * (HH + 4.f), A1 = FVector2D(CX, CY) + D * (HH + 10.f);
				P.Line(A0.X, A0.Y, A1.X, A1.Y, FDragonUIStyle::Color(EDragonColor::Shadow), 3.f);
				P.Line(A0.X, A0.Y, A1.X, A1.Y, C, 1.5f);
			}
		}
		break;
	}
	default: break;
	}

	float RightX = CX + W * 0.5f + 6.f;
	if (H.bInLight)
	{
		// The flame tick: a small Ember teardrop (its own shape: it is not one of the eyes).
		const float FX = CX + W * 0.5f + 12.f, FY = CY + 2.f, S = W * 0.3f;
		const FVector2D Flame[6] = {
			FVector2D(FX, FY - S * 1.2f), FVector2D(FX + S * 0.45f, FY - S * 0.1f), FVector2D(FX + S * 0.35f, FY + S * 0.45f),
			FVector2D(FX, FY + S * 0.6f), FVector2D(FX - S * 0.35f, FY + S * 0.45f), FVector2D(FX - S * 0.45f, FY - S * 0.1f) };
		P.Poly(TArrayView<const FVector2D>(Flame, 6), FDragonUIStyle::Color(EDragonColor::Ember));
		P.Disc(FX, FY + S * 0.2f, S * 0.18f, FDragonUIStyle::Color(EDragonColor::Frost, 0.9f), 8);
		RightX = FX + S * 0.6f + 6.f;
	}

	// The state's name, for a moment after it changes (Micro, beside the eye).
	if (Cap.Band != EBand::Count && Cap.ChangedAt >= 0.0)
	{
		const float Age = (float)(Ctx.Now - Cap.ChangedAt);
		const float Hold = CaptionS.Get();
		const float LA = Age < Hold ? 1.f : FMath::Clamp(1.f - (Age - Hold) / 0.6f, 0.f, 1.f);
		if (LA > 0.01f)
			P.Txt(Cap.Label[(int32)Cap.Band], RightX, CY - 8.f, EDragonType::Micro, FDragonUIStyle::WithAlpha(B == EBand::Lit ? Amber : Mist, LA), 0.f, EDragonTextFx::Outline);
	}
	P.PopAlpha();
}
