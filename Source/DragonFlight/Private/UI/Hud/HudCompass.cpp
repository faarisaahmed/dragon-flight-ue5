#include "UI/Hud/DragonHudModules.h"

#include "Core/DragonHudCore.h"
#include "DragonIds.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

namespace
{
	/** A distance shown in whole steps (10 m under 1 km, 100 m above), so the label changes rarely. */
	int32 DistanceKey(float Metres)
	{
		if (Metres < 0.f) return -1;
		return Metres < 1000.f ? FMath::RoundToInt(Metres / 10.f) : 100000 + FMath::RoundToInt(Metres / 100.f);
	}

	/** A small chevron pointing left (Dir -1) or right (+1): the ribbon's end caret. */
	void Caret(FDragonPainter& P, float X, float Y, float Dir, const FLinearColor& C)
	{
		const FVector2D Pts[3] = { FVector2D(X - 3.f * Dir, Y - 4.f), FVector2D(X + 2.f * Dir, Y), FVector2D(X - 3.f * Dir, Y + 4.f) };
		P.Lines(TArrayView<const FVector2D>(Pts, 3), C, 1.5f);
	}

	/** ▲ (bUp) or ▼: the objective is far above or below him. */
	void HeightCaret(FDragonPainter& P, float X, float Y, bool bUp, const FLinearColor& C)
	{
		const float S = bUp ? -1.f : 1.f;
		const FVector2D Tri[3] = { FVector2D(X - 3.5f, Y - 2.f * S), FVector2D(X + 3.5f, Y - 2.f * S), FVector2D(X, Y + 3.f * S) };
		P.Tris(TArrayView<const FVector2D>(Tri, 3), C);
	}
}

void FHudCompass::Tick(const FHudCtx& Ctx)
{
	if (Points[0].IsEmpty())
	{
		static const TCHAR* Keys[8] = { TEXT("ui.hud.compass.n"), TEXT("ui.hud.compass.ne"), TEXT("ui.hud.compass.e"), TEXT("ui.hud.compass.se"),
			TEXT("ui.hud.compass.s"), TEXT("ui.hud.compass.sw"), TEXT("ui.hud.compass.w"), TEXT("ui.hud.compass.nw") };
		static const TCHAR* Fallback[8] = { TEXT("N"), TEXT("NE"), TEXT("E"), TEXT("SE"), TEXT("S"), TEXT("SW"), TEXT("W"), TEXT("NW") };
		for (int32 i = 0; i < 8; ++i)
			Points[i] = FDragonStrings::Find(Keys[i]) ? FDragonStrings::Get(Keys[i]).ToString() : FString(Fallback[i]);
	}

	const FUiFlightView& Fl = Ctx.F().Flight;
	const int32 Heading = Fl.bValid ? (FMath::RoundToInt(Fl.HeadingDeg) % 360 + 360) % 360 : 0;
	if (Heading != LastHeading)
	{
		LastHeading = Heading;
		HeadingStr = FString::Printf(TEXT("%03d"), Heading);
	}

	const FUiObjectiveView& O = Ctx.F().Objective;
	const int32 Key = (O.Objective.IsVisible() && !O.bTold) ? DistanceKey(O.DistanceM) : -1;
	if (Key != LastObjectiveDist)
	{
		LastObjectiveDist = Key;
		ObjectiveDistStr = Key >= 0 ? FDragonUIFormat::Distance(O.DistanceM).ToString() : FString();
	}
}

void FHudCompass::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned CompassY(TEXT("Compass.Y"), 28.f);
	static FDragonTuned SpanPx(TEXT("Compass.SpanPx"), 640.f);
	static FDragonTuned RangeDeg(TEXT("Compass.RangeDeg"), 110.f);
	static FDragonTuned CardPx(TEXT("Compass.CardPx"), 27.f);
	static FDragonTuned InterPx(TEXT("Compass.InterPx"), 17.f);
	static FDragonTuned HeadingY(TEXT("Compass.HeadingY"), 52.f);
	static FDragonTuned MarkerY(TEXT("Compass.MarkerY"), 8.f);
	static FDragonTuned MarkerPx(TEXT("Compass.MarkerPx"), 14.f);
	static FDragonTuned WindMinMS(TEXT("Compass.WindMinMS"), 6.f);
	static FDragonTuned RuleY(TEXT("Compass.RuleY"), 18.f);
	static FDragonTuned PlaceM(TEXT("Compass.PlaceM"), 3000.f);

	const float A = Ctx.Alpha(EHudElement::Compass);
	const FUiHudFrame& F = Ctx.F();
	if (A <= 0.003f || !F.Flight.bValid) return;
	P.PushAlpha(A);

	const float CX = Ctx.CentreX();
	const float Y = Ctx.FromTop(CompassY.Get());
	const float Span = SpanPx.Get();
	const float Range = FMath::Max(RangeDeg.Get(), 10.f);
	const float Half = Range * 0.5f;
	const double Heading = F.Flight.HeadingDeg;
	auto ToX = [&](double Off) { return CX + (float)(Off / Range) * Span; };
	// The edges fade quadratically, as the canvas ribbon did.
	auto EdgeA = [&](double Off) { return 1.f - FMath::Square(FMath::Min((float)FMath::Abs(Off) / Half, 1.f)); };

	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);

	// The knotted rule: its knot marks straight ahead. It sits a little higher than the canvas's so
	// the heading numerals below it never cross the knot.
	const float RuleTop = Y + RuleY.Get();
	const float LineY = RuleTop + Span / 32.f;   // the rule's hairline is at mid-height of its 1:16 texture
	P.RuleInk(CX, RuleTop, Span, 1.f, FDragonUIStyle::Color(EDragonColor::Bronze, 0.85f));

	for (int32 d = 0; d < 360; d += 15)
	{
		const double Off = DragonCore::Hud::CompassOffset(d, Heading);
		if (FMath::Abs(Off) > Half) continue;
		const float X = ToX(Off);
		const float EA = EdgeA(Off);
		if (d % 90 == 0)
			P.Txt(Points[(d / 45) % 8], X, Y - 2.f, EDragonType::H2, FDragonUIStyle::WithAlpha(d == 0 ? Bronze : Frost, EA), 0.5f, EDragonTextFx::Outline, CardPx.Get());
		else if (d % 45 == 0)
			P.Txt(Points[(d / 45) % 8], X, Y + 4.f, EDragonType::Numeral, FDragonUIStyle::WithAlpha(Frost, EA * 0.8f), 0.5f, EDragonTextFx::Outline, InterPx.Get());
		else
			P.Line(X, Y + 10.f, X, Y + 20.f, FDragonUIStyle::WithAlpha(Frost, EA * 0.6f), 1.5f);
	}

	// Heading: three digits in fixed cells under the knot.
	P.Digits(HeadingStr, CX, Y + HeadingY.Get(), EDragonType::Numeral, Frost, 0.5f, InterPx.Get());

	// Wind: a quiet streamer at the bearing it blows from, only when it is worth knowing.
	const FUiClockView& Clk = F.Clock;
	if (Clk.WindMS > WindMinMS.Get())
	{
		const double Off = DragonCore::Hud::CompassOffset(Clk.WindFromDeg, Heading);
		if (FMath::Abs(Off) <= Half)
		{
			const float X = ToX(Off), WY = LineY - 9.f;
			const FLinearColor C = FDragonUIStyle::Color(EDragonColor::Mist, 0.5f * EdgeA(Off));
			for (int32 Row = 0; Row < 2; ++Row)
			{
				FVector2D Pts[6];
				for (int32 k = 0; k < 6; ++k)
				{
					const float T = k / 5.f;
					Pts[k] = FVector2D(X - 11.f + 22.f * T, WY + Row * 4.f + FMath::Sin(T * 2.f * UE_PI) * 1.4f);
				}
				P.Lines(TArrayView<const FVector2D>(Pts, 6), C, 1.f);
			}
		}
	}

	// Markers ride above the ribbon. Out of range: clamped to its ends with a caret, the objective
	// first, at most two a side.
	const float MY = Ctx.FromTop(MarkerY.Get()) + MarkerPx.Get() * 0.5f;
	int32 Clamped[2] = { 0, 0 };
	auto DrawMarker = [&](const FUiMarkerView& M, bool bObjective)
	{
		const double Off = M.CompassOffsetDeg;
		const bool bIn = FMath::Abs(Off) <= Half;
		float X, MA;
		if (bIn)
		{
			X = ToX(Off);
			MA = FMath::Max(EdgeA(Off), bObjective ? 0.5f : 0.f);
		}
		else
		{
			const int32 Side = Off < 0.0 ? 0 : 1;
			if (Clamped[Side] >= 2) return;
			const float Dir = Side == 0 ? -1.f : 1.f;
			X = CX + Dir * (Span * 0.5f + 10.f + Clamped[Side] * (MarkerPx.Get() + 4.f));
			++Clamped[Side];
			MA = bObjective ? 0.9f : 0.6f;
			Caret(P, X + Dir * (MarkerPx.Get() * 0.5f + 5.f), MY, Dir, FDragonUIStyle::Color(EDragonColor::Mist, MA));
		}
		if (MA <= 0.01f) return;
		const float R = MarkerPx.Get() * 0.5f;
		if (bObjective)
		{
			const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember, MA);
			P.Ring(X, MY, R - 1.f, Ember, 1.6f);
			P.Disc(X, MY, 1.8f, Ember, 8);
			if (!ObjectiveDistStr.IsEmpty() && bIn)
			{
				// The distance pill sits UNDER the ribbon on the heading's row (y >= 44, inside the safe
				// area; beside the ring it printed at y 16: round 1, item 2), centred on the ring and
				// stepping aside when the objective is near straight ahead so it never covers the heading.
				const float DW = P.DigitsWidth(ObjectiveDistStr, EDragonType::Numeral, 15.f);
				const float HW = P.DigitsWidth(HeadingStr, EDragonType::Numeral, InterPx.Get()) * 0.5f + 14.f;
				float DX = X - DW * 0.5f;
				if (DX < CX + HW && DX + DW > CX - HW) DX = X >= CX ? CX + HW : CX - HW - DW;
				const float DY = Y + HeadingY.Get() + (InterPx.Get() - 15.f) * 0.6f;
				P.Digits(ObjectiveDistStr, DX, DY, EDragonType::Numeral, FDragonUIStyle::Color(EDragonColor::Ember, MA), 0.f, 15.f);
			}
			const float Dh = F.Objective.DeltaHeightM;
			if (FMath::Abs(Dh) > 80.f) HeightCaret(P, X - R - 7.f, MY, Dh > 0.f, Ember);
			return;
		}
		switch (M.Kind)
		{
		case EDragonMarkerKind::Pin:
			P.Diamond(X, MY, R * 0.6f, FDragonUIStyle::Color(EDragonColor::Ember, MA), false, 1.4f);
			break;
		case EDragonMarkerKind::Hunt:
			P.Line(X, MY - R, X, MY + R, FDragonUIStyle::Color(EDragonColor::Madder, MA), 2.f);
			break;
		case EDragonMarkerKind::Place:
		default:
		{
			static const FName Lair(TEXT("marker.lair"));
			if (M.Icon == Lair) P.Knot(X, MY, MarkerPx.Get(), FDragonUIStyle::Color(EDragonColor::Bronze, MA));
			else P.Disc(X, MY, 3.f, FDragonUIStyle::Color(EDragonColor::Woad, MA), 10);
			// The name shows when the place is near the centre of the ribbon (±4°).
			if (bIn && FMath::Abs(Off) < 4.0 && !M.Label.IsEmpty())
				P.Txt(M.Label.ToString(), X + 8.f, MY - 9.f, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Mist, MA), 0.f, EDragonTextFx::Outline, 13.f);
			break;
		}
		}
	};
	for (const FUiMarkerView& M : F.Markers)
		if (M.Kind == EDragonMarkerKind::Story && M.Alpha > 0.f) DrawMarker(M, true);
	for (const FUiMarkerView& M : F.Markers)
		if (M.Kind != EDragonMarkerKind::Story && (M.Kind != EDragonMarkerKind::Place || M.DistanceM <= PlaceM.Get())) DrawMarker(M, false);

	P.PopAlpha();
}
