#include "UI/Hud/DragonHudModules.h"

#include "DragonStoryTypes.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

namespace
{
	// Function-local statics: an FName must not be built during static initialisation.
	float ObjectiveY() { static FDragonTuned V(TEXT("Objective.Y"), 112.f); return V.Get(); }
	float ObjectiveMaxW() { static FDragonTuned V(TEXT("Objective.MaxW"), 820.f); return V.Get(); }
	float DoneHoldS() { static FDragonTuned V(TEXT("Objective.DoneHoldS"), 1.4f); return V.Get(); }
	float ChapterCardS() { static FDragonTuned V(TEXT("Banner.ChapterS"), 4.2f); return V.Get(); }

	constexpr float LinePx = 28.f;          // H2
	constexpr float CollapsedScale = 0.8f;  // SYS_UI §5.4: the collapsed line at H2 x 0.8
	constexpr float SubPx = 22.f;           // italic Garamond under 22 px clotted (round 2, item 3)
	constexpr float PillPx = 17.f;
	constexpr float EyebrowRuleW = 64.f;

	int32 DistanceKey(float Metres)
	{
		if (Metres < 0.f) return -1;
		return Metres < 1000.f ? FMath::RoundToInt(Metres / 10.f) : 100000 + FMath::RoundToInt(Metres / 100.f);
	}

	/** The incised hairline: bronze over a dark line one pixel down. */
	void Incised(FDragonPainter& P, float X0, float X1, float Y, float A)
	{
		P.Line(X0, Y + 1.f, X1, Y + 1.f, FDragonUIStyle::Color(EDragonColor::Shadow, 0.7f * A), 1.f);
		P.Line(X0, Y, X1, Y, FDragonUIStyle::Color(EDragonColor::BronzeDim, A), 1.f);
	}

	/** Is the compass showing the objective's distance under its ring (FHudCompass: a Story marker inside the ribbon)? */
	bool CompassShowsDistance(const FHudCtx& Ctx)
	{
		static FDragonTuned RangeDeg(TEXT("Compass.RangeDeg"), 110.f);
		if (Ctx.Alpha(EHudElement::Compass) <= 0.05f) return false;
		const float Half = FMath::Max(RangeDeg.Get(), 10.f) * 0.5f;
		for (const FUiMarkerView& M : Ctx.F().Markers)
		{
			if (M.Kind == EDragonMarkerKind::Story && M.Alpha > 0.f && FMath::Abs(M.CompassOffsetDeg) <= Half) return true;
		}
		return false;
	}
}

void FHudObjective::TakeIncoming(const FUiObjectiveView& In, double Now)
{
	if (bHasShown)
	{
		Outgoing = Shown;
		bHasOutgoing = true;
		OutgoingAt = Now;
	}
	bHasShown = In.Objective.IsVisible();
	if (bHasShown)
	{
		Shown = In;
		ChangedAt = Now;
		SubChangedAt = Now;
		DoneAt = In.Objective.bDone ? Now : -1.0;
		LastDistance = -2;
	}
	bPending = false;
}

void FHudObjective::Tick(const FHudCtx& Ctx)
{
	const FUiObjectiveView& In = Ctx.F().Objective;
	const double Now = Ctx.Now;
	const double Hold = DoneHoldS();
	const bool bHoldingDone = bHasShown && Shown.Objective.bDone && DoneAt >= 0.0 && Now < DoneAt + Hold;

	// The chapter card (FHudBanners) owns the top of the screen while it plays: the same rule as there.
	const FString& Chapter = In.Objective.Chapter.ToString();
	if (!Chapter.IsEmpty() && !Chapter.Equals(LastChapter, ESearchCase::CaseSensitive))
	{
		LastChapter = Chapter;
		ChapterAt = Now;
	}

	if (In.Objective.Serial != LastSerial)
	{
		LastSerial = In.Objective.Serial;
		const bool bSameObjective = bHasShown && In.Objective.IsVisible() && Shown.Objective.Line.EqualTo(In.Objective.Line);
		if (bSameObjective && !bPending)
		{
			// The same objective, updated in place: completion, a hint, warmer words.
			if (In.Objective.bDone && !Shown.Objective.bDone) DoneAt = Now;
			if (!Shown.Objective.Sub.EqualTo(In.Objective.Sub) || !Shown.Objective.Directions.EqualTo(In.Objective.Directions)) SubChangedAt = Now;
			Shown = In;
		}
		else if (bHoldingDone) bPending = true;     // a finished objective holds 1.4 s before the next slides in
		else TakeIncoming(In, Now);
	}
	if (bPending && !bHoldingDone) TakeIncoming(In, Now);

	// Live numbers of the objective on screen (distance, bearing) without re-animating it.
	if (bHasShown && !bPending && In.Objective.Serial == Shown.Objective.Serial)
	{
		Shown.DistanceM = In.DistanceM;
		Shown.BearingDeg = In.BearingDeg;
		Shown.DeltaHeightM = In.DeltaHeightM;
		Shown.bTold = In.bTold;
	}

	const int32 Key = (bHasShown && !Shown.bTold && Shown.Objective.bHasTarget) ? DistanceKey(Shown.DistanceM) : -1;
	if (Key != LastDistance)
	{
		LastDistance = Key;
		DistanceStr = Key >= 0 ? FDragonUIFormat::Distance(Shown.DistanceM).ToString() : FString();
	}

	if (bHasOutgoing && Now - OutgoingAt > FDragonUIStyle::Motion(EDragonMotion::Panel)) bHasOutgoing = false;

	// Full (all three lines) or collapsed (the line alone): the machine decides, the tracker eases.
	const bool bCollapsed = !Ctx.Presence || Ctx.Presence->IsObjectiveCollapsed();
	const float Swap = FDragonUIStyle::IsReducedMotion() ? 0.12f : FDragonUIStyle::Motion(EDragonMotion::Panel);
	Expand.Tick(Ctx.Dt, bCollapsed ? 0.f : 1.f, Swap, Swap);
}

bool FHudObjective::IsAnimating() const
{
	const double Now = DragonUINow();
	const float Panel = FDragonUIStyle::Motion(EDragonMotion::Panel);
	return (bHasShown && Now - ChangedAt < Panel) || bHasOutgoing || bPending
		|| (Expand.Value > 0.01f && Expand.Value < 0.99f)
		|| (DoneAt >= 0.0 && Now - DoneAt < FDragonUIStyle::Motion(EDragonMotion::InkDraw) + 0.1f);
}

void FHudObjective::PaintOne(FDragonPainter& P, const FHudCtx& Ctx, const FUiObjectiveView& V, float Expand01, float Alpha,
	float OffsetY, double Since, bool bLive) const
{
	if (Alpha <= 0.003f) return;
	P.PushAlpha(Alpha);
	const FDragonObjective& O = V.Objective;
	const float CX = Ctx.CentreX();
	const float MaxW = ObjectiveMaxW();
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const float Ink = FDragonUIStyle::Motion(EDragonMotion::InkDraw);
	float Y = Ctx.FromTop(ObjectiveY()) + OffsetY;

	// Why: the chapter eyebrow, its rules inked outward from the words (the knot-led draw).
	const FString& Chapter = O.Chapter.ToString();
	if (Expand01 > 0.01f && !Chapter.IsEmpty())
	{
		P.PushAlpha(Expand01);
		const FVector2D Sz = P.Measure(Chapter, EDragonType::Eyebrow);
		P.Txt(Chapter, CX, Y, EDragonType::Eyebrow, FDragonUIStyle::Color(EDragonColor::Bronze), 0.5f, EDragonTextFx::Outline);
		const float Draw = bReduced ? 1.f : DragonEase::Out((float)((Since - 0.06) / FMath::Max(Ink, 1e-3f)));
		const float RY = Y + (float)Sz.Y * 0.55f;
		const float Gap = 14.f, Len = EyebrowRuleW * FMath::Max(Draw, 0.02f);
		const float L0 = CX - (float)Sz.X * 0.5f - Gap, R0 = CX + (float)Sz.X * 0.5f + Gap;
		Incised(P, L0 - Len, L0, RY, 1.f);
		Incised(P, R0, R0 + Len, RY, 1.f);
		P.Diamond(L0 - Len, RY, 2.5f, FDragonUIStyle::Color(EDragonColor::Bronze), true);
		P.Diamond(R0 + Len, RY, 2.5f, FDragonUIStyle::Color(EDragonColor::Bronze), true);
		P.PopAlpha();
		Y += ((float)Sz.Y + 6.f) * Expand01;
	}

	// What: the line. Collapsed it shrinks to H2 x 0.8; a long line is set smaller rather than run
	// past the column (no wrapping on the HUD).
	const FString& Line = O.Line.ToString();
	float Px = FMath::Lerp(LinePx * CollapsedScale, LinePx, Expand01);
	const float LineW = (float)P.Measure(Line, EDragonType::H2, Px).X;
	if (LineW > MaxW) Px *= FMath::Max(MaxW / LineW, 0.7f);
	// (M3 round 2) a soft dark scrim behind the line and its sub line: white italic over bright terrain or
	// sky was unreadable (radial, ~35 % at the centre, no visible edge)
	{
		const FString& SubS = O.Sub.ToString();
		const float SubW = Expand01 > 0.01f && !SubS.IsEmpty() ? FMath::Min((float)P.Measure(SubS, EDragonType::ProseItalic, SubPx).X, MaxW) : 0.f;
		const float BlockW = FMath::Max(FMath::Min(LineW, MaxW), SubW);
		const float BlockH = Px * 1.2f + (Expand01 > 0.01f ? SubPx * 1.6f : 0.f);
		P.SoftEllipse(CX, Y + BlockH * 0.5f, BlockW * 0.5f + 70.f, BlockH * 0.5f + 34.f, FDragonUIStyle::Color(EDragonColor::Shadow, 0.35f * Expand01 + 0.2f * (1.f - Expand01)));
	}
	FLinearColor LineC = FDragonUIStyle::Color(EDragonColor::Frost);
	if (O.bDone)
	{
		// Complete: the line warms to Ember and a check knot draws on beside it (SYS_UI §5.4).
		const double DoneSince = bLive && DoneAt >= 0.0 ? Ctx.Now - DoneAt : 10.0;
		const float T = bReduced ? 1.f : DragonEase::Out((float)(DoneSince / FMath::Max(Ink, 1e-3f)));
		LineC = FMath::Lerp(LineC, FDragonUIStyle::Color(EDragonColor::Ember), FMath::Clamp(T * 1.5f, 0.f, 1.f));
		const FVector2D Sz = P.Measure(Line, EDragonType::H2, Px);
		static const FName CheckKnot(TEXT("check.knot"));
		const float KnotPx = Px * 0.85f * (bReduced ? 1.f : FMath::Lerp(0.96f, 1.f, T));
		P.Icon(CheckKnot, CX - (float)Sz.X * 0.5f - KnotPx * 0.5f - 12.f, Y + (float)Sz.Y * 0.5f, KnotPx, FDragonUIStyle::Color(EDragonColor::Ember, T));
	}
	const FVector2D LineSz = P.Txt(Line, CX, Y, EDragonType::H2, LineC, 0.5f, EDragonTextFx::Outline, Px);
	Y += (float)LineSz.Y + 4.f * Expand01;

	// How: the sub line (or Told directions) in the book face, with the distance pill.
	if (Expand01 > 0.01f)
	{
		const FString& Sub = (V.bTold && !O.Directions.IsEmpty()) ? O.Directions.ToString() : O.Sub.ToString();
		// The distance once on screen: while the compass shows it under the objective's ring, the
		// line here drops it ("2.4 km" printed three times: round 2, item 20).
		const bool bPill = bLive && !DistanceStr.IsEmpty() && !V.bTold && !CompassShowsDistance(Ctx);
		if (!Sub.IsEmpty() || bPill)
		{
			// A changed sub line (a hint, a warmth word) rises in on its own.
			const FVector2D Rise = DragonRise(Ctx.Now, bLive ? SubChangedAt : -1.0);
			P.PushAlpha(Expand01 * (float)Rise.Y);
			const float SubW = Sub.IsEmpty() ? 0.f : FMath::Min((float)P.Measure(Sub, EDragonType::ProseItalic, SubPx).X, MaxW);
			const float PillGap = Sub.IsEmpty() ? 0.f : 22.f;
			const float PillW = bPill ? 14.f + P.DigitsWidth(DistanceStr, EDragonType::Numeral, PillPx) : 0.f;
			float X = CX - (SubW + PillGap + PillW) * 0.5f;
			const float SY = Y + (float)Rise.X;
			if (!Sub.IsEmpty())
			{
				// Frost, not Mist: grey italic over bright cloud had no contrast left (round 1, item 2).
				P.Txt(Sub, X, SY, EDragonType::ProseItalic, FDragonUIStyle::Color(EDragonColor::Frost, 0.9f), 0.f, EDragonTextFx::Outline, SubPx);
				X += SubW + PillGap;
			}
			if (bPill)
			{
				// The pill: an Ember diamond (the waypoint's mark) and exact numerals, no box.
				const float MidY = SY + SubPx * 0.68f;
				P.Diamond(X + 4.f, MidY, 4.f, FDragonUIStyle::Color(EDragonColor::Ember), false, 1.4f);
				P.Digits(DistanceStr, X + 14.f, MidY - PillPx * 0.62f, EDragonType::Numeral, FDragonUIStyle::Color(EDragonColor::Frost), 0.f, PillPx);
			}
			P.PopAlpha();
		}
	}
	P.PopAlpha();
}

void FHudObjective::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	float A = Ctx.Alpha(EHudElement::Objective);
	// Hidden while the chapter card plays, then it fades back.
	if (ChapterAt >= 0.0)
	{
		const double After = Ctx.Now - (ChapterAt + ChapterCardS());
		A *= FMath::Clamp((float)(After / 0.4), 0.f, 1.f);
	}
	if (A <= 0.003f) return;
	P.PushAlpha(A);

	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const float Panel = bReduced ? 0.12f : FDragonUIStyle::Motion(EDragonMotion::Panel);
	const float Slide = bReduced ? 0.f : 12.f;
	const float Expand01 = FMath::Clamp(Expand.Value, 0.f, 1.f);

	// A soft local scrim under the block (900x160, black 0.30): the top band thins out by y 112-195,
	// and over bright cloud the line and its sub needed a footing of their own (round 1, item 2).
	static FDragonTuned ScrimW(TEXT("Objective.ScrimW"), 900.f);
	static FDragonTuned ScrimH(TEXT("Objective.ScrimH"), 190.f);
	static FDragonTuned ScrimA(TEXT("Objective.ScrimA"), 0.45f);
	if (bHasShown || bHasOutgoing)
		P.SoftEllipse(Ctx.CentreX(), Ctx.FromTop(ObjectiveY()) + 40.f * FMath::Lerp(0.6f, 1.f, Expand01), ScrimW.Get() * 0.5f,
			ScrimH.Get() * 0.5f * FMath::Lerp(0.6f, 1.f, Expand01), FLinearColor(0.f, 0.f, 0.f, ScrimA.Get()));

	// The old objective slides up and out while the new one rises in (Panel: crossfade + 12 px).
	if (bHasOutgoing)
	{
		const float T = FMath::Clamp((float)((Ctx.Now - OutgoingAt) / Panel), 0.f, 1.f);
		PaintOne(P, Ctx, Outgoing, Expand01, 1.f - DragonEase::InQuad(T), -Slide * DragonEase::Out(T), 10.0, false);
	}
	if (bHasShown)
	{
		const double Since = Ctx.Now - ChangedAt;
		const float T = DragonEase::Out((float)(Since / Panel));
		PaintOne(P, Ctx, Shown, Expand01, T, Slide * (1.f - T), Since, true);
	}
	P.PopAlpha();
}
