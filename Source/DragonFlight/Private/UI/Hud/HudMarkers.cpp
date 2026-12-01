#include "UI/Hud/DragonHudModules.h"

#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

namespace
{
	constexpr int32 MaxMarkers = 16;    // the builder's budget (SYS_UI §5.5)

	int32 DistanceKey(float Metres)
	{
		if (Metres < 0.f) return -1;
		return Metres < 1000.f ? FMath::RoundToInt(Metres / 10.f) : 100000 + FMath::RoundToInt(Metres / 100.f);
	}

	/** The off-screen chevron: a filled arrowhead pointing along Angle (0 = right, +pi/2 = down). */
	void Chevron(FDragonPainter& P, const FVector2D& At, float Angle, float Size, const FLinearColor& C)
	{
		const FVector2D D(FMath::Cos(Angle), FMath::Sin(Angle));
		const FVector2D N(-D.Y, D.X);
		const FVector2D Tip = At + D * Size;
		const FVector2D Back = At - D * (Size * 0.35f);
		const FVector2D Tri[6] = { Tip, At - D * Size * 0.6f + N * Size * 0.8f, Back, Tip, Back, At - D * Size * 0.6f - N * Size * 0.8f };
		P.Tris(TArrayView<const FVector2D>(Tri, 6), C);
	}
}

void FHudMarkers::Tick(const FHudCtx& Ctx)
{
	if (DistStr.Num() != MaxMarkers)
	{
		DistStr.SetNum(MaxMarkers);
		DistKey.Init(-2, MaxMarkers);
	}
	const TArray<FUiMarkerView>& Ms = Ctx.F().Markers;
	const bool bTold = Ctx.F().Objective.bTold;
	for (int32 i = 0; i < FMath::Min(Ms.Num(), MaxMarkers); ++i)
	{
		const FUiMarkerView& M = Ms[i];
		// Told guidance never shows a distance on the objective (SYS_UI §5.4).
		const int32 Key = (M.Kind == EDragonMarkerKind::Story && bTold) ? -1 : DistanceKey(M.DistanceM);
		if (Key != DistKey[i])
		{
			DistKey[i] = Key;
			DistStr[i] = Key >= 0 ? FDragonUIFormat::Distance(M.DistanceM).ToString() : FString();
		}
	}
}

void FHudMarkers::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned RingPx(TEXT("Markers.RingPx"), 24.f);
	static FDragonTuned PinPx(TEXT("Markers.PinPx"), 14.f);

	const float A = Ctx.Alpha(EHudElement::Markers);
	const FUiHudFrame& F = Ctx.F();
	if (A <= 0.003f || F.Markers.Num() == 0) return;
	P.PushAlpha(A);

	// The builder projected into the frame's view size; the layer's own size is the same in practice.
	const FVector2D Scale(F.ViewSize.X > 1.0 ? Ctx.Size.X / F.ViewSize.X : 1.0, F.ViewSize.Y > 1.0 ? Ctx.Size.Y / F.ViewSize.Y : 1.0);
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	// Breathe (SYS_UI §1.5): 0.92 <-> 1.0 scale, 0.7 <-> 1.0 alpha on 2.4 s; static under Reduce Motion.
	const float B = bReduced ? 1.f : DragonEase::Breathe(Ctx.Now);
	const float BreatheScale = FMath::Lerp(0.92f, 1.f, B);
	const float BreatheA = FMath::Lerp(0.7f, 1.f, B);
	const FLinearColor Shadow = FDragonUIStyle::Color(EDragonColor::Shadow);

	for (int32 i = 0; i < FMath::Min(F.Markers.Num(), MaxMarkers); ++i)
	{
		const FUiMarkerView& M = F.Markers[i];
		const float MA = M.Alpha * (M.bOccluded ? 0.35f : 1.f);
		if (MA <= 0.01f) continue;
		const FVector2D Pos = M.ScreenPos * Scale;
		const bool bLabel = !M.bOccluded && DistStr.IsValidIndex(i) && !DistStr[i].IsEmpty();

		if (M.Kind == EDragonMarkerKind::Story)
		{
			const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember, MA);
			if (M.bOnScreen)
			{
				// A search circle (an area objective): a quiet dashed ring at its projected size.
				const float R = RingPx.Get() * 0.5f;
				if (M.RadiusPx > R * 2.f)
				{
					constexpr int32 Dashes = 12;
					const FLinearColor Dash = FDragonUIStyle::Color(EDragonColor::Ember, 0.35f * MA);
					for (int32 k = 0; k < Dashes; ++k)
					{
						const float A0 = (k + 0.2f) / Dashes * 2.f * UE_PI;
						const float A1 = (k + 0.8f) / Dashes * 2.f * UE_PI;
						P.Arc(Pos.X, Pos.Y, M.RadiusPx, A0, A1, Dash, 1.5f, 6);
					}
				}
				// The ring: a dark halo under it so it reads over snow and sky, then the breathing Ember.
				const float RR = R * BreatheScale;
				P.Ring(Pos.X, Pos.Y, RR, FDragonUIStyle::WithAlpha(Shadow, MA), 4.f);
				P.Ring(Pos.X, Pos.Y, RR, FDragonUIStyle::WithAlpha(Ember, BreatheA), 2.f);
				P.Disc(Pos.X, Pos.Y, 2.f, Ember, 8);
				if (!M.bPrecise) P.Ring(Pos.X, Pos.Y, RR + 5.f, FDragonUIStyle::WithAlpha(Ember, 0.35f), 1.f);
				if (bLabel)
					P.Digits(DistStr[i], Pos.X, Pos.Y + R + 6.f, EDragonType::Numeral, FDragonUIStyle::Color(EDragonColor::Frost, MA), 0.5f, 17.f);
			}
			else
			{
				// Pinned to the safe box along the ray from the centre (EdgePin): the chevron points
				// out toward it, the ring and the distance hug inward.
				const FVector2D D(FMath::Cos(M.EdgeAngleRad), FMath::Sin(M.EdgeAngleRad));
				Chevron(P, Pos, M.EdgeAngleRad, 9.f, Ember);
				const FVector2D RingAt = Pos - D * 16.f;
				P.Ring(RingAt.X, RingAt.Y, 7.f * BreatheScale, FDragonUIStyle::WithAlpha(Ember, BreatheA), 1.8f);
				if (bLabel)
				{
					const FVector2D LabelAt = Pos - D * 40.f;
					P.Digits(DistStr[i], LabelAt.X, LabelAt.Y - 9.f, EDragonType::Numeral, FDragonUIStyle::Color(EDragonColor::Frost, MA), 0.5f, 17.f);
				}
			}
			continue;
		}

		// Places and pins only where he can see them (within 1.5 km, inside the view).
		if (!M.bOnScreen || M.Kind == EDragonMarkerKind::Hunt) continue;
		const float Px = PinPx.Get();
		static const FName PlaceIcon(TEXT("marker.place"));
		static const FName LairIcon(TEXT("marker.lair"));
		if (M.Kind == EDragonMarkerKind::Pin)
		{
			P.Diamond(Pos.X, Pos.Y, Px * 0.45f, FDragonUIStyle::Color(EDragonColor::Ember, MA), false, 1.5f);
			P.Diamond(Pos.X, Pos.Y, 2.f, FDragonUIStyle::Color(EDragonColor::Ember, MA), true);
		}
		else if (M.Icon == LairIcon)
			P.Knot(Pos.X, Pos.Y, Px + 4.f, FDragonUIStyle::Color(EDragonColor::Bronze, MA));
		else
			P.Icon(M.Icon.IsNone() ? PlaceIcon : M.Icon, Pos.X, Pos.Y, Px, FDragonUIStyle::Color(EDragonColor::Woad, MA));
		if (!M.bOccluded && !M.Label.IsEmpty() && M.DistanceM < 600.f)
			P.Txt(M.Label.ToString(), Pos.X, Pos.Y + Px * 0.5f + 4.f, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Mist, MA), 0.5f, EDragonTextFx::Outline, 13.f);
	}
	P.PopAlpha();
}
