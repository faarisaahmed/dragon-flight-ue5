#include "UI/Hud/DragonHudModules.h"

#include "DragonIds.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

namespace
{
	FText Label(const FName Key, const TCHAR* Fallback)
	{
		return FDragonStrings::Find(Key) ? FDragonStrings::Get(Key) : FText::FromString(Fallback);
	}

	FName InjuryIcon(EUiInjury Kind)
	{
		static const FName Torn(TEXT("injury.torn")), Bruised(TEXT("injury.bruised")), Dazed(TEXT("injury.dazed")), Soaked(TEXT("injury.soaked"));
		switch (Kind)
		{
		case EUiInjury::Bruised: return Bruised;
		case EUiInjury::Dazed: return Dazed;
		case EUiInjury::Soaked: return Soaked;
		default: return Torn;
		}
	}
}

void FHudCondition::Tick(const FHudCtx& Ctx)
{
	const FUiConditionView& C = Ctx.F().Condition;
	const float Swap = FDragonUIStyle::Motion(EDragonMotion::Small);
	Spent.Tick(Ctx.Dt, C.Vigour01 < 0.3f ? 1.f : 0.f, Swap, Swap);
	const float Panel = FDragonUIStyle::Motion(EDragonMotion::Panel);
	Tight.Tick(Ctx.Dt, C.Bind01 >= 0.8f ? 1.f : 0.f, Panel, Panel);
	FedShown.Tick(Ctx.Dt, C.bShowFed ? 1.f : 0.f, Panel, Panel);
	WetShown.Tick(Ctx.Dt, C.bShowWet ? 1.f : 0.f, Panel, Panel);
}

void FHudCondition::PaintNeeds(FDragonPainter& P, const FUiConditionView& C, float Right, float Y) const
{
	// Right to left: Wet (the soaked glyph), then Fed (a herring). Each sits in a hairline ring with an arc that
	// fills clockwise from the top with its level: Frost for wet, Bronze for fed (Madder when he is hungry).
	constexpr float Px = 22.f, Gap = 18.f, RingR = Px * 0.5f + 5.f;
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Shadow = FDragonUIStyle::Color(EDragonColor::Shadow, 0.6f);
	float X = Right - RingR;
	auto Ring = [&P, Shadow](float CX, float CY, float R, float Level01, const FLinearColor& Col)
	{
		P.Disc(CX, CY, R + 1.f, FDragonUIStyle::WithAlpha(Shadow, 0.35f), 24);
		P.Arc(CX, CY, R, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI, FLinearColor(1.f, 1.f, 1.f, 0.12f), 1.5f);
		if (Level01 > 0.005f) P.Arc(CX, CY, R, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI * FMath::Clamp(Level01, 0.f, 1.f), Col, 2.f);
	};
	if (WetShown.Value > 0.01f)
	{
		P.PushAlpha(WetShown.Value);
		Ring(X, Y, RingR, C.Wet01, FDragonUIStyle::Color(EDragonColor::Frost));
		P.Icon(TEXT("injury.soaked"), X, Y, Px, Mist);
		P.Txt(Label(TEXT("ui.hud.cond.wet"), TEXT("Wet")).ToString(), X, Y + RingR + 2.f, EDragonType::Micro, Mist, 0.5f, EDragonTextFx::Outline);
		P.PopAlpha();
		X -= 2.f * RingR + Gap;
	}
	if (FedShown.Value > 0.01f)
	{
		P.PushAlpha(FedShown.Value);
		const bool bHungry = C.Fed01 < 0.35f;
		Ring(X, Y, RingR, C.Fed01, FDragonUIStyle::Color(bHungry ? EDragonColor::Madder : EDragonColor::Bronze));
		// A herring: a lens of a body, a forked tail, an eye.
		TArray<FVector2D, TInlineAllocator<12>> Body;
		for (int32 i = 0; i < 10; ++i)
		{
			const float A = 2.f * UE_PI * i / 10.f;
			Body.Add(FVector2D(X + 2.f + 8.f * FMath::Cos(A), Y + 3.6f * FMath::Sin(A) * (0.75f + 0.25f * FMath::Cos(A))));
		}
		P.Poly(Body, Mist);
		const FVector2D Tail[3] = { FVector2D(X - 5.f, Y), FVector2D(X - 10.f, Y - 4.5f), FVector2D(X - 10.f, Y + 4.5f) };
		P.Tris(Tail, Mist);
		P.Disc(X + 6.5f, Y - 0.8f, 1.1f, Shadow, 8);
		P.Txt(Label(TEXT("ui.hud.cond.fed"), TEXT("Fed")).ToString(), X, Y + RingR + 2.f, EDragonType::Micro, bHungry ? FDragonUIStyle::Color(EDragonColor::Madder) : Mist, 0.5f, EDragonTextFx::Outline);
		P.PopAlpha();
	}
}

void FHudCondition::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned CondX(TEXT("Cond.X"), 1856.f);
	static FDragonTuned CondY(TEXT("Cond.Y"), 1036.f);
	static FDragonTuned BarW(TEXT("Cond.BarW"), 220.f);

	const FUiConditionView& C = Ctx.F().Condition;
	const float A = Ctx.Alpha(EHudElement::Condition);
	if (A <= 0.003f) return;
	P.PushAlpha(A);

	const float Right = Ctx.FromRight(CondX.Get());
	float Y = Ctx.FromBottom(CondY.Get());
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Madder = FDragonUIStyle::Color(EDragonColor::Madder);

	// Bottom up: injuries, bind, vigour.
	if (C.Injuries.Num() > 0)
	{
		// Each injury: its glyph with a radial timer of what is left (SYS_UI §6.5).
		constexpr float Px = 24.f, Gap = 12.f;
		float X = Right - Px * 0.5f;
		const float IY = Y - Px * 0.5f;
		for (int32 i = C.Injuries.Num() - 1; i >= 0; --i)
		{
			const FUiInjury& Inj = C.Injuries[i];
			P.Arc(X, IY, Px * 0.5f + 4.f, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI, FLinearColor(1.f, 1.f, 1.f, 0.10f), 1.5f);
			if (Inj.Remaining01 > 0.f)
				P.Arc(X, IY, Px * 0.5f + 4.f, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI * FMath::Clamp(Inj.Remaining01, 0.f, 1.f), FDragonUIStyle::Color(EDragonColor::BronzeDim), 1.5f);
			P.Icon(InjuryIcon(Inj.Kind), X, IY, Px, Mist);
			X -= Px + Gap + 8.f;
		}
		// The newest injury's name beside the row (the full list is in Journey).
		const FUiInjury& Last = C.Injuries.Last();
		if (!Last.Name.IsEmpty())
			P.Txt(Last.Name.ToString(), X + Px * 0.5f, IY - 8.f, EDragonType::Micro, FDragonUIStyle::Color(EDragonColor::Mist), 1.f, EDragonTextFx::Outline);
		Y -= Px + 14.f;
	}

	if (C.Bind01 > 0.f)
	{
		// Bind: ten knots in Rope (playtest round 2: crossed cords read as ten failures). From 8 up they draw
		// together (2 px closer each) and turn Madder: shape and colour both say "nearly pinned".
		const int32 Filled = FMath::Clamp(FMath::CeilToInt(C.Bind01 * 10.f - 0.01f), 0, 10);
		const float SegW = 16.f;
		const float Gap = FMath::Lerp(5.f, 3.f, Tight.Value);
		const FLinearColor Cord = FMath::Lerp(FDragonUIStyle::Color(EDragonColor::Rope), Madder, Tight.Value);
		const float SH = 10.f, SY = Y - SH - 2.f;
		float X = Right - SegW;
		for (int32 i = 9; i >= 0; --i)
		{
			if (i < Filled)
			{
				P.Disc(X + SegW * 0.5f, SY + SH * 0.5f, 5.5f, FDragonUIStyle::Color(EDragonColor::Shadow, 0.6f), 10);
				P.Knot(X + SegW * 0.5f, SY + SH * 0.5f, 13.f, Cord);
			}
			else P.Line(X + 3.f, SY + SH * 0.5f, X + SegW - 3.f, SY + SH * 0.5f, FLinearColor(1.f, 1.f, 1.f, 0.2f), 1.f);
			X -= SegW + Gap;
		}
		P.Txt(Label(TEXT("ui.hud.cond.bind"), TEXT("Bind")).ToString(), X + SegW + Gap - 10.f, SY - 1.f, EDragonType::Micro, Mist, 1.f, EDragonTextFx::Outline);
		Y -= SH + 16.f;
	}

	// Weariness (C5; playtest round 2: "VIGOUR" contradicted the canon meter): 220 x 4, filling from the left
	// as he tires, the newest part a Madder ghost; at 70 % (vigour under 30 %) it turns Madder and reads SPENT.
	const float W = BarW.Get(), BH = 4.f;
	const float BX = Right - W, BY = Y - BH - 2.f;
	const float V = FMath::Clamp(1.f - C.Vigour01, 0.f, 1.f);                                       // weariness
	const float G = FMath::Clamp(1.f - FMath::Max(C.VigourGhost01, C.Vigour01), 0.f, 1.f);          // ... before the last drain
	P.Rect(BX - 1.f, BY - 1.f, W + 2.f, BH + 2.f, FDragonUIStyle::Color(EDragonColor::Shadow, 0.6f));
	P.Rect(BX, BY, W, BH, FLinearColor(1.f, 1.f, 1.f, 0.12f));
	const FLinearColor Fill = FMath::Lerp(FDragonUIStyle::Color(EDragonColor::Frost), Madder, Spent.Value);
	P.Rect(BX, BY, W * G, BH, Fill);
	if (V > G) P.Rect(BX + W * G, BY, W * (V - G), BH, FDragonUIStyle::Color(EDragonColor::Madder, 0.6f));
	if (C.bMending && V > 0.02f)
	{
		// Mending: a Moss shimmer runs along the bar (a still hairline under Reduce Motion).
		const FLinearColor Moss = FDragonUIStyle::Color(EDragonColor::Moss, 0.85f);
		if (FDragonUIStyle::IsReducedMotion()) P.Rect(BX, BY - 2.f, W * V, 1.f, Moss);
		else
		{
			const float Seg = FMath::Min(40.f, W * V);
			const float T = (float)FMath::Fmod(Ctx.Now, 1.6) / 1.6f;
			const float SX = BX + (W * V - Seg) * T;
			P.RectH(SX, BY - 2.f, Seg * 0.5f, 1.f, FDragonUIStyle::WithAlpha(Moss, 0.f), Moss);
			P.RectH(SX + Seg * 0.5f, BY - 2.f, Seg * 0.5f, 1.f, Moss, FDragonUIStyle::WithAlpha(Moss, 0.f));
		}
	}

	// The label crossfades WEARINESS -> SPENT, left-aligned over the bar.
	const float LY = BY - 18.f;
	if (Spent.Value < 0.99f)
		P.Txt(Label(TEXT("ui.hud.cond.weariness"), TEXT("Weariness")).ToString(), BX, LY, EDragonType::Micro, FDragonUIStyle::WithAlpha(Mist, 1.f - Spent.Value), 0.f, EDragonTextFx::Outline);
	if (Spent.Value > 0.01f)
		P.Txt(Label(TEXT("ui.hud.cond.spent"), TEXT("Spent")).ToString(), BX, LY, EDragonType::Micro, FDragonUIStyle::WithAlpha(Madder, Spent.Value), 0.f, EDragonTextFx::Outline);

	// M4: Fed and Wet wings, a row above the bar's label.
	if (FedShown.Value > 0.01f || WetShown.Value > 0.01f) PaintNeeds(P, C, Right, LY - 36.f);

	P.PopAlpha();
}
