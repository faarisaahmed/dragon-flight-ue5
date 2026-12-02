#include "UI/Hud/DragonHudHunt.h"

#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"
#include "UI/Hud/DragonHudModules.h"

// SYS_UI §6.2-6.3: the invisible ring round the centre. Arcs say "someone off-screen has seen you"
// (length grows with awareness); chevrons say "a net is coming from there" with a ring closing on its
// time to impact. Always drawn (it survives HUD mode Off: it is the one thing that keeps a player out of
// a net), but not under a cutscene.

namespace
{
	constexpr float MaxTti = 2.5f;

	/** Ring bearing (0 = up, clockwise) -> the painter's angle (0 = right, clockwise on screen). */
	float PainterAngle(float Bearing) { return Bearing - UE_HALF_PI; }

	/** A filled arrowhead at At pointing along Angle (painter convention). */
	void Arrow(FDragonPainter& P, const FVector2D& At, float Angle, float Size, const FLinearColor& C)
	{
		const FVector2D D(FMath::Cos(Angle), FMath::Sin(Angle));
		const FVector2D N(-D.Y, D.X);
		const FVector2D Tip = At + D * (Size * 0.5f);
		const FVector2D Back = At - D * (Size * 0.15f);
		const FVector2D L = At - D * (Size * 0.5f) + N * (Size * 0.45f);
		const FVector2D R = At - D * (Size * 0.5f) - N * (Size * 0.45f);
		const FVector2D Tri[6] = { Tip, L, Back, Tip, Back, R };
		P.Tris(TArrayView<const FVector2D>(Tri, 6), C);
	}

	/** The same arrowhead as an outline (the throw-net's second, heavier chevron behind the first). */
	void ArrowOutline(FDragonPainter& P, const FVector2D& At, float Angle, float Size, const FLinearColor& C, float Thick)
	{
		const FVector2D D(FMath::Cos(Angle), FMath::Sin(Angle));
		const FVector2D N(-D.Y, D.X);
		const FVector2D Pts[3] = { At - D * (Size * 0.5f) + N * (Size * 0.45f), At + D * (Size * 0.5f), At - D * (Size * 0.5f) - N * (Size * 0.45f) };
		P.Lines(TArrayView<const FVector2D>(Pts, 3), C, Thick);
	}
}

void FHudThreatRing::Tick(const FHudCtx& Ctx)
{
	const FUiHuntView& H = Ctx.F().Hunt;
	const bool bAny = H.bActive && (H.Arcs.Num() > 0 || H.Incoming.Num() > 0);
	Shown.Tick(Ctx.Dt, bAny ? 1.f : 0.f, FDragonUIStyle::Motion(EDragonMotion::HudIn), 0.3f);

	for (const FUiIncoming& In : H.Incoming)
		if (!FirstSeen.Contains(In.Id)) FirstSeen.Add(In.Id, Ctx.Now);
	if (FirstSeen.Num() > H.Incoming.Num())
		for (auto It = FirstSeen.CreateIterator(); It; ++It)
		{
			bool bLive = false;
			for (const FUiIncoming& In : H.Incoming) if (In.Id == It.Key()) { bLive = true; break; }
			if (!bLive) It.RemoveCurrent();
		}
}

void FHudThreatRing::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned RingR(TEXT("Hunt.RingR"), 0.32f);   // clear of his wings in the chase camera
	static FDragonTuned ArcThick(TEXT("Hunt.ArcThick"), 4.f);
	static FDragonTuned ChevronPx(TEXT("Hunt.ChevronPx"), 18.f);
	static FDragonTuned TtiRingMax(TEXT("Hunt.TtiRingMax"), 48.f);
	static FDragonTuned TtiRingMin(TEXT("Hunt.TtiRingMin"), 12.f);
	static FDragonTuned LeadThick(TEXT("Hunt.LeadThick"), 1.5f);

	const FUiHudFrame& F = Ctx.F();
	const FUiHuntView& H = F.Hunt;
	if (Shown.Value <= 0.003f || !H.bActive || F.Cinema.bScene) return;
	P.PushAlpha(Shown.Value);

	const FVector2D Scale(F.ViewSize.X > 1.0 ? Ctx.Size.X / F.ViewSize.X : 1.0, F.ViewSize.Y > 1.0 ? Ctx.Size.Y / F.ViewSize.Y : 1.0);
	const FVector2D C = Ctx.Size * 0.5;
	const float R = (float)Ctx.Size.Y * RingR.Get();
	const float Th = ArcThick.Get();
	const bool bNoFlash = Ctx.Settings && Ctx.Settings->bReduceFlashes;
	const FLinearColor Shadow = FDragonUIStyle::Color(EDragonColor::Shadow);

	// Arcs: 8 deg + 22 deg x awareness, alpha 0.4 + 0.6 x awareness. Alert arcs carry an outward tick
	// at their middle and merged ones a dot per extra hunter: the meaning holds without the colours.
	for (const FUiThreatArc& Arc : H.Arcs)
	{
		const float Aw = FMath::Clamp(Arc.Aware01, 0.f, 1.f);
		const float Half = FMath::DegreesToRadians(8.f + 22.f * Aw) * 0.5f;
		const float Mid = PainterAngle(Arc.AngleRad);
		const float AA = 0.4f + 0.6f * Aw;
		const FLinearColor Col = FDragonUIStyle::Color(Arc.bAlert ? EDragonColor::Madder : EDragonColor::Amber, AA);
		// A 2 px dark halo each side: the arcs sit over sky, sea and his own dark wings alike.
		P.Arc(C.X, C.Y, R, Mid - Half, Mid + Half, FDragonUIStyle::WithAlpha(Shadow, FMath::Min(1.f, AA * 1.6f)), Th + 4.f);
		P.Arc(C.X, C.Y, R, Mid - Half, Mid + Half, Col, Th);
		const FVector2D D(FMath::Cos(Mid), FMath::Sin(Mid));
		if (Arc.bAlert)
		{
			const FVector2D A0 = C + D * (R + Th), A1 = C + D * (R + Th + 7.f);
			P.Line(A0.X, A0.Y, A1.X, A1.Y, Col, 2.f);
		}
		for (int32 k = 1; k < FMath::Min(Arc.Count, 4); ++k)
		{
			const FVector2D Dot = C + D * (R - Th - 4.f - (k - 1) * 6.f);
			P.Disc(Dot.X, Dot.Y, 1.8f, Col, 8);
		}
	}

	// Incoming nets (TTI <= 2.5 s): a chevron on the ring pointing in at him, a ring closing 48 -> 12 px
	// on the time to impact, a flash in the last 0.4 s; on-screen nets add a hairline 0.4 s ahead. Nets
	// are Ember arrowheads (eyes and arcs are Madder: a net must never be mistaken for a watcher), with
	// a 2 px dark halo; a swing not yet thrown is the same arrowhead hollow.
	const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	for (const FUiIncoming& In : H.Incoming)
	{
		const float Tti = FMath::Clamp(In.Tti, 0.f, MaxTti);
		const double* Seen = FirstSeen.Find(In.Id);
		const float Age = Seen ? (float)(Ctx.Now - *Seen) : 1.f;
		const float InA = FMath::Clamp(Age / FDragonUIStyle::Motion(EDragonMotion::HudIn), 0.f, 1.f);
		const float Ang = PainterAngle(In.AngleRad);
		const FVector2D D(FMath::Cos(Ang), FMath::Sin(Ang));
		const FVector2D At = C + D * R;
		float Px = ChevronPx.Get() * (H.bFirstIncoming ? 1.3f : 1.f);

		const bool bLast = Tti < 0.4f && !In.bWindingUp;
		FLinearColor Col = Ember;
		if (bLast)
		{
			// The flash alternates Ember and Frost (a brightness change, so it reads colour-blind too).
			Col = bNoFlash ? Ember : (FMath::Fmod((float)Ctx.Now * 8.f, 1.f) < 0.5f ? Frost : Ember);
			Px *= 1.1f;
		}
		Col.A *= InA;
		const FLinearColor Halo = FDragonUIStyle::WithAlpha(Shadow, FMath::Min(1.f, InA * 1.6f));

		// M6a gear-read: the closing ring (and its ticks) only for gear he has read; otherwise the chevron alone.
		if (In.bTtiRead)
		{
			const float RingD = FMath::Lerp(TtiRingMin.Get(), TtiRingMax.Get(), Tti / MaxTti);
			P.Ring(At.X, At.Y, RingD * 0.5f, Halo, (bLast ? 2.f : 1.5f) + 4.f);
			P.Ring(At.X, At.Y, RingD * 0.5f, FDragonUIStyle::WithAlpha(Col, bLast ? 1.f : (In.bWindingUp ? 0.5f : 0.75f)), bLast ? 2.f : 1.5f);
			// a tick per half second left, round the ring: what the reading of the gear taught him
			for (int32 k = 0; k < FMath::CeilToInt32(Tti / 0.5f) && k < 5; ++k)
			{
				const float TA = -UE_HALF_PI + k * (UE_TWO_PI / 5.f);
				const FVector2D T0 = At + FVector2D(FMath::Cos(TA), FMath::Sin(TA)) * (RingD * 0.5f + 2.f);
				const FVector2D T1 = At + FVector2D(FMath::Cos(TA), FMath::Sin(TA)) * (RingD * 0.5f + 6.f);
				P.Line(T0.X, T0.Y, T1.X, T1.Y, FDragonUIStyle::WithAlpha(Col, 0.8f), 1.5f);
			}
		}

		// The chevron points inward: the net comes from there toward him.
		const float InAng = Ang + UE_PI;
		if (In.bWindingUp)
		{
			ArrowOutline(P, At, InAng, Px, Halo, 2.f + 4.f);
			ArrowOutline(P, At, InAng, Px, Col, 2.f);
			continue;
		}
		if (In.Kind == EUiIncomingKind::ThrowNet)
		{
			ArrowOutline(P, At - D * (Px * 0.35f), InAng, Px, Halo, 2.f + 4.f);
			ArrowOutline(P, At - D * (Px * 0.35f), InAng, Px, Col, 2.f);
		}
		Arrow(P, At, InAng, Px + 6.f, Halo);
		Arrow(P, At, InAng, Px, Col);

		if (In.bOnScreen)
		{
			// Where it will be in 0.4 s: a fine dashed Ember line at 60 %, fading out toward the net and ending
			// in a short tick across its path (playtest round 2: a solid shaded 3 px bar from the net read as the
			// pole of a butterfly net; the fleyg pole stays in the thrower's hand).
			const FVector2D S = In.ScreenPos * Scale, L = In.LeadTo * Scale;
			const float Len = (float)FVector2D::Distance(S, L);
			if (Len > 4.f)
			{
				const FVector2D Dir = (L - S) / Len;
				constexpr float Dash = 5.f, Gap = 4.f;
				for (float A0 = 0.f; A0 < Len; A0 += Dash + Gap)
				{
					const float A1 = FMath::Min(Len, A0 + Dash);
					const float Fade = 0.6f * InA * FMath::Clamp((A0 + A1) * 0.5f / Len, 0.15f, 1.f);
					const FVector2D P0 = S + Dir * A0, P1 = S + Dir * A1;
					P.Line(P0.X, P0.Y, P1.X, P1.Y, FDragonUIStyle::Color(EDragonColor::Ember, Fade), LeadThick.Get());
				}
				const FVector2D N(-Dir.Y, Dir.X);
				const FVector2D T0 = L + N * 5.f, T1 = L - N * 5.f;
				P.Line(T0.X, T0.Y, T1.X, T1.Y, FDragonUIStyle::WithAlpha(Shadow, 0.6f * InA), LeadThick.Get() + 2.f);
				P.Line(T0.X, T0.Y, T1.X, T1.Y, FDragonUIStyle::Color(EDragonColor::Ember, 0.85f * InA), LeadThick.Get());
			}
			P.Diamond(S.X, S.Y, 3.f, FDragonUIStyle::Color(EDragonColor::Ember, 0.8f * InA), true);
		}
	}
	P.PopAlpha();
}
