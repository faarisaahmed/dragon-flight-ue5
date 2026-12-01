#include "UI/Hud/DragonHudModules.h"

#include "DragonIds.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

namespace
{
	FText Label(const FName Key, const TCHAR* Fallback)
	{
		return FDragonStrings::Find(Key) ? FDragonStrings::Get(Key) : FText::FromString(Fallback);
	}

	/**
	 * The part of a diamond below a level, filled: the next spark charge fills bottom-up as it
	 * recharges (SYS_UI §5.6). Sutherland-Hodgman against y >= level on the convex diamond.
	 */
	void DiamondFill(FDragonPainter& P, float CX, float CY, float R, float Fill01, const FLinearColor& C)
	{
		if (Fill01 <= 0.f) return;
		const float Level = CY + R - 2.f * R * FMath::Clamp(Fill01, 0.f, 1.f);
		const FVector2D In[4] = { FVector2D(CX, CY - R), FVector2D(CX + R, CY), FVector2D(CX, CY + R), FVector2D(CX - R, CY) };
		FVector2D Out[6];
		int32 N = 0;
		for (int32 i = 0; i < 4; ++i)
		{
			const FVector2D& A = In[i];
			const FVector2D& B = In[(i + 1) % 4];
			const bool bA = A.Y >= Level, bB = B.Y >= Level;
			if (bA) Out[N++] = A;
			if (bA != bB)
			{
				const double T = (Level - A.Y) / (B.Y - A.Y);
				Out[N++] = A + (B - A) * T;
			}
		}
		if (N >= 3) P.Poly(TArrayView<const FVector2D>(Out, N), C);
	}
}

void FHudInstruments::Tick(const FHudCtx& Ctx)
{
	const FUiFlightView& Fl = Ctx.F().Flight;
	if (!Fl.bValid) return;
	const uint8 Units = Ctx.Settings ? (uint8)Ctx.Settings->Units : 0;
	if (Units != LastUnits)
	{
		// A units change re-formats everything at once (no easing across units).
		LastUnits = Units;
		Speed.Snap(FDragonUIFormat::SpeedValue(Fl.SpeedMS));
		LastSpeed = -1;
		LastAlt = LastAgl = MIN_int64;
		UnitStr = FDragonUIFormat::SpeedUnit().ToString();
	}

	// Exact numerals that never jitter: sampled at 10 Hz, eased at 12/s (SYS_UI §1.4).
	Speed.Tick(Ctx.Dt, FDragonUIFormat::SpeedValue(Fl.SpeedMS));
	Alt.Tick(Ctx.Dt, Fl.AltitudeM);
	Agl.Tick(Ctx.Dt, Fl.AglM);
	if (Speed.Rounded() != LastSpeed)
	{
		LastSpeed = Speed.Rounded();
		SpeedStr = FString::Printf(TEXT("%lld"), FMath::Max(LastSpeed, 0ll));
	}
	if (Alt.Rounded() != LastAlt)
	{
		LastAlt = Alt.Rounded();
		AltStr = FDragonUIFormat::Altitude((float)LastAlt).ToString();
	}
	if (Agl.Rounded() != LastAgl)
	{
		LastAgl = Agl.Rounded();
		AglStr = FDragonUIFormat::Altitude((float)FMath::Max(LastAgl, 0ll)).ToString();
	}
	if (!Fl.ModeName.ToString().Equals(ModeStr, ESearchCase::CaseSensitive)) ModeStr = Fl.ModeName.ToString();

	// All six spent: the row flashes Madder once.
	if (Fl.Shots <= 0 && LastShots > 0) SpentFlashAt = Ctx.Now;
	LastShots = Fl.Shots;
	FlatOut.Tick(Ctx.Dt, Fl.bFlatOut ? 1.f : 0.f, FDragonUIStyle::Motion(EDragonMotion::HudIn), 0.5f);
}

void FHudInstruments::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned InstrX(TEXT("Instr.X"), 64.f);
	static FDragonTuned BaseY(TEXT("Instr.BaseY"), 1036.f);
	static FDragonTuned InstrH(TEXT("Instr.H"), 150.f);
	static FDragonTuned SpeedPx(TEXT("Instr.SpeedPx"), 64.f);
	static FDragonTuned DiamondR(TEXT("Instr.DiamondR"), 5.f);
	static FDragonTuned DiamondGap(TEXT("Instr.DiamondGap"), 17.f);

	const FUiFlightView& Fl = Ctx.F().Flight;
	const float A = Ctx.Alpha(EHudElement::Instruments);
	if (A <= 0.003f || !Fl.bValid) return;
	P.PushAlpha(A);

	const float X = Ctx.FromLeft(InstrX.Get());
	const float Base = Ctx.FromBottom(BaseY.Get());
	const float Top = Base - InstrH.Get();
	const float TX = X + 22.f;
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Faint = FDragonUIStyle::Color(EDragonColor::Faint);

	// The bronze stem with the knot at its head (the canvas block), incised: a dark line beside it.
	P.Line(X + 1.f, Top + 34.f, X + 1.f, Base, FDragonUIStyle::Color(EDragonColor::Shadow, 0.6f), 1.f);
	P.Line(X, Top + 34.f, X, Base, FDragonUIStyle::Color(EDragonColor::BronzeDim), 1.f);
	P.Knot(X, Top + 15.f, 30.f, FDragonUIStyle::Color(EDragonColor::Bronze));

	// The spark: six diamonds; the next empty one fills bottom-up while it recharges.
	const float R = DiamondR.Get();
	const float Flash = SpentFlashAt >= 0.0 ? FMath::Clamp(1.f - (float)((Ctx.Now - SpentFlashAt) / 0.2), 0.f, 1.f) : 0.f;
	const float FlashA = (Ctx.Settings && Ctx.Settings->bReduceFlashes) ? 0.5f * Flash : Flash;
	const FLinearColor Plasma = FDragonUIStyle::Color(EDragonColor::Plasma, 0.95f);
	const FLinearColor Empty = FMath::Lerp(FLinearColor(1.f, 1.f, 1.f, 0.22f), FDragonUIStyle::Color(EDragonColor::Madder), FlashA);
	const int32 MaxShots = FMath::Clamp(Fl.MaxShots, 1, 12);
	for (int32 i = 0; i < MaxShots; ++i)
	{
		const float DX = TX + 6.f + i * DiamondGap.Get(), DY = Top + 15.f;
		if (i < Fl.Shots) P.Diamond(DX, DY, R, Plasma, true);
		else
		{
			if (i == Fl.Shots && Fl.ShotRecharge01 > 0.f) DiamondFill(P, DX, DY, R, Fl.ShotRecharge01, FDragonUIStyle::Color(EDragonColor::Plasma, 0.5f));
			P.Diamond(DX, DY, R, Empty, false, 1.2f);
		}
	}

	if (Fl.bGrounded)
	{
		// The ground set: no speed, the gait name only (SYS_UI §5.2).
		P.Txt(ModeStr, TX, Top + 40.f, EDragonType::H2, Frost, 0.f, EDragonTextFx::Outline);
		P.PopAlpha();
		return;
	}

	P.Txt(ModeStr, TX + 6.f + MaxShots * DiamondGap.Get() + 10.f, Top + 7.f, EDragonType::Eyebrow, FDragonUIStyle::Color(EDragonColor::Bronze), 0.f);

	// Speed: NumeralXL in fixed cells; Ember while flat out.
	const FLinearColor SpeedC = FMath::Lerp(Frost, FDragonUIStyle::Color(EDragonColor::Ember), FlatOut.Value);
	const float Px = SpeedPx.Get();
	const FVector2D SpeedSz = P.Digits(SpeedStr, TX, Top + 26.f, EDragonType::NumeralXL, SpeedC, 0.f, Px);
	P.Txt(UnitStr, TX + (float)SpeedSz.X + 8.f, Top + 26.f + Px * 0.56f, EDragonType::Micro, Mist, 0.f);

	// ALT and GROUND. GROUND turns Amber (with a ▼, so it is not colour alone) under 20 m when not landing.
	const float RY = Base - 30.f;
	const FText AltLabel = Label(TEXT("ui.hud.unit.alt"), TEXT("Alt"));
	const FText GroundLabel = Label(TEXT("ui.hud.unit.ground"), TEXT("Ground"));
	// Mist, outlined: Faint is banned under 15 px (SYS_UI §1.3; round 2, item 3).
	const FVector2D A1 = P.Txt(AltLabel.ToString(), TX, RY + 5.f, EDragonType::Micro, Mist, 0.f, EDragonTextFx::Outline);
	const FVector2D A2 = P.Digits(AltStr, TX + (float)A1.X + 6.f, RY, EDragonType::Numeral, Frost, 0.f, 19.f);
	const float BX = TX + (float)A1.X + 6.f + (float)A2.X + 26.f;
	const FVector2D B1 = P.Txt(GroundLabel.ToString(), BX, RY + 5.f, EDragonType::Micro, Mist, 0.f, EDragonTextFx::Outline);
	const bool bLow = Fl.AglM < 20.f && !Fl.bLanding && !Fl.bSwimming;
	float VX = BX + (float)B1.X + 6.f;
	if (bLow)
	{
		const FLinearColor Amber = FDragonUIStyle::Color(EDragonColor::Amber);
		const FVector2D Tri[3] = { FVector2D(VX, RY + 7.f), FVector2D(VX + 8.f, RY + 7.f), FVector2D(VX + 4.f, RY + 13.f) };
		P.Tris(TArrayView<const FVector2D>(Tri, 3), Amber);
		VX += 12.f;
		P.Digits(AglStr, VX, RY, EDragonType::Numeral, Amber, 0.f, 19.f);
	}
	else P.Digits(AglStr, VX, RY, EDragonType::Numeral, Frost, 0.f, 19.f);

	P.PopAlpha();
}
