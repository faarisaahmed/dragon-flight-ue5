#include "UI/Hud/DragonHudModules.h"

#include "DragonIds.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

namespace
{
	FText RegionText(const FName Key, const TCHAR* Fallback)
	{
		return FDragonStrings::Find(Key) ? FDragonStrings::Get(Key) : FText::FromString(Fallback);
	}
}

void FHudRegion::Tick(const FHudCtx& Ctx)
{
	const FUiRegionView& R = Ctx.F().Region;
	const bool bKnown = !R.IslandId.IsNone() && !R.Name.IsEmpty();
	const bool bOver = bKnown && R.bOver;
	// The sub line changes in 0.1 km steps; re-format only then (no string work in paint).
	const int32 Dist = bKnown ? FMath::RoundToInt(R.DistanceKm * 10.f) : -1;

	const bool bPlaceChanged = !bHaveShown || R.IslandId != ShownId || bOver != bShownOver;
	if (bPlaceChanged || Dist != LastDistance)
	{
		static const FName OpenSeaKey(TEXT("ui.hud.region.open_sea"));
		static const FName OverheadKey(TEXT("ui.hud.region.overhead"));
		static const FName NearKey(TEXT("ui.hud.region.near"));
		TitleStr = bOver ? R.Name.ToString() : RegionText(OpenSeaKey, TEXT("Open Sea")).ToString();
		// (M3 round 1: "Overhead" read as debug) over an island the sub line is its epithet ("the beacon isle")
		if (bOver)
		{
			const FText Gloss = FDragonIds::IsKnown(R.IslandId) ? FDragonIds::Gloss(R.IslandId) : FText::GetEmpty();
			SubStr = Gloss.IsEmpty() ? RegionText(OverheadKey, TEXT("Overhead")).ToString() : Gloss.ToString();
		}
		else if (bKnown)
		{
			FFormatNamedArguments Args;
			Args.Add(TEXT("name"), R.Name);
			Args.Add(TEXT("distance"), FDragonUIFormat::Distance(R.DistanceKm * 1000.f));
			SubStr = FDragonStrings::Format(NearKey, Args).ToString();
		}
		else SubStr.Reset();
		LastDistance = Dist;
	}
	if (bPlaceChanged)
	{
		// A new name draws in (the rule inks out from the name, the knot leading): only when the
		// place itself changes, not when the distance ticks.
		ChangedAt = Ctx.Now;
		ShownId = R.IslandId;
		bShownOver = bOver;
		bHaveShown = true;
	}
	// The Regard tell arrives as a finished sentence ("they call him the Stranger"): the model formats it
	// through ui.hud.tell.format, so formatting it again here would double the lead-in (M3 fix round 2).
	if (!R.Tell.ToString().Equals(TellRaw, ESearchCase::CaseSensitive))
	{
		TellRaw = R.Tell.ToString();
		TellStr = TellRaw;
	}
}

bool FHudRegion::IsAnimating() const
{
	return ChangedAt >= 0.0 && DragonUINow() - ChangedAt < FDragonUIStyle::Motion(EDragonMotion::BannerIn);
}

void FHudRegion::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned RegionX(TEXT("Region.X"), 64.f);
	static FDragonTuned RegionY(TEXT("Region.Y"), 34.f);
	static FDragonTuned RegionPx(TEXT("Region.Px"), 26.f);
	static FDragonTuned RuleW(TEXT("Region.RuleW"), 150.f);
	static FDragonTuned SubPx(TEXT("Region.SubPx"), 15.f);

	// The arrival banner says the name in the centre: the corner block steps aside while it shows,
	// so the screen never prints the same place twice (round 1, item 2).
	// (It is gone by the time the banner is half in: a ghosted corner block with its outline read as a smudge.)
	const float A = Ctx.Alpha(EHudElement::Region) * (1.f - FMath::Clamp(Ctx.ArrivalCover * 2.f, 0.f, 1.f));
	if (A <= 0.003f || TitleStr.IsEmpty()) return;
	P.PushAlpha(A);

	const float X = Ctx.FromLeft(RegionX.Get());
	const float Y = Ctx.FromTop(RegionY.Get());
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const double Since = Ctx.Now - ChangedAt;

	// The name rises in (Rise: +6 px, 200 ms); the rule inks out behind it over InkDraw.
	const FVector2D Rise = DragonRise(Ctx.Now, ChangedAt);
	const float Ink = FDragonUIStyle::Motion(EDragonMotion::InkDraw);
	const float Draw01 = bReduced ? 1.f : DragonEase::Out((float)((Since - 0.06) / FMath::Max(Ink, 1e-3f)));

	// (M3 round 2) a soft dark scrim behind the block, as behind the objective (bright sky, sunlit cliffs)
	P.SoftEllipse(X + RuleW.Get() * 0.75f, Y + RegionPx.Get() * 1.2f, RuleW.Get() * 1.25f + 40.f, RegionPx.Get() * 2.4f, FDragonUIStyle::Color(EDragonColor::Shadow, 0.32f));
	P.PushAlpha(Rise.Y);
	const FVector2D TitleSz = P.Txt(TitleStr, X, Y + (float)Rise.X, EDragonType::H2, FDragonUIStyle::Color(EDragonColor::Frost), 0.f, EDragonTextFx::Outline, RegionPx.Get());
	P.PopAlpha();

	// The incised rule: a bronze hairline over a dark one, ending in a small diamond (the canvas
	// HUD's line + diamond, now cut rather than drawn).
	const float RuleY = Y + FMath::Max((float)TitleSz.Y, RegionPx.Get() * 1.3f) + 4.f;
	const float RuleEnd = X + RuleW.Get() * FMath::Max(Draw01, 0.02f);
	P.Line(X, RuleY + 1.f, RuleEnd, RuleY + 1.f, FDragonUIStyle::Color(EDragonColor::Shadow, 0.7f), 1.f);
	P.Line(X, RuleY, RuleEnd, RuleY, FDragonUIStyle::Color(EDragonColor::BronzeDim), 1.f);
	P.Diamond(RuleEnd, RuleY, 3.f, FDragonUIStyle::Color(EDragonColor::Bronze), true);

	float LineY = RuleY + 8.f;
	if (!SubStr.IsEmpty())
	{
		// (M3 round 2: the heavy-outlined sans clashed with the engraved title) the book face's italic with a
		// soft shadow (EDragonTextFx::Outline on Garamond is a shadow and a faint halo, no outline)
		const float ItPx = FMath::Max(SubPx.Get() + 5.f, 20.f);
		const FVector2D SubSz = P.Txt(SubStr, X, LineY, EDragonType::ProseItalic, FDragonUIStyle::Color(EDragonColor::Frost, 0.92f), 0.f, EDragonTextFx::Outline, ItPx);
		LineY += FMath::Max((float)SubSz.Y, ItPx * 1.2f);
	}
	// Saga: what this island calls him (the Regard tell), quiet and in the book face.
	if (!TellStr.IsEmpty())
		P.Txt(TellStr, X, LineY + 2.f, EDragonType::ProseItalic, FDragonUIStyle::Color(EDragonColor::Frost, 0.85f), 0.f, EDragonTextFx::Outline, FMath::Max(SubPx.Get() + 4.f, 22.f));   // italic Garamond never under 22 px (round 2, item 3)

	P.PopAlpha();
}
