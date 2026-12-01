#include "UI/Hud/DragonHudHunt.h"

#include "DragonHuntTypes.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"
#include "UI/Hud/DragonHudModules.h"

// SYS_Hunters §11 "Bind meter" part two: WHERE he is held. A top-view silhouette (head up, his left
// wing on the screen's left, as seen from above) with a glyph at each restraint: a net diamond on a
// wing, the throw-net square over his back, the strap at the wing roots, the jesses at the legs, the
// hood on the head. Each glyph's fill drains with its integrity; a bite draws an Ember arc round it.
// (How MUCH he is held is FHudCondition's ten crossed cords, fed Bind01.)

namespace
{
	/** The silhouette's 96-unit design grid mapped to the drawn size. */
	struct FGrid
	{
		float CX = 0.f, CY = 0.f, U = 1.f;
		FVector2D At(float X, float Y) const { return FVector2D(CX + X * U, CY + Y * U); }
	};

	FVector2D AttachPoint(EUiAttach Where)
	{
		switch (Where)
		{
		case EUiAttach::WingL: return FVector2D(-27.f, -7.f);
		case EUiAttach::WingR: return FVector2D(27.f, -7.f);
		case EUiAttach::Body: return FVector2D(0.f, -4.f);
		case EUiAttach::Legs: return FVector2D(0.f, 11.f);
		case EUiAttach::Head: return FVector2D(0.f, -38.f);
		default: return FVector2D::ZeroVector;
		}
	}

	int32 GlyphKey(const FUiRestraintGlyph& G) { return (int32)G.Where * 8 + (int32)G.Kind; }

	void Silhouette(FDragonPainter& P, const FGrid& G, const FLinearColor& Fill, const FLinearColor& Edge)
	{
		// Wings: two membrane triangles each, the leading edge drawn as a line (the arm).
		for (int32 Side = -1; Side <= 1; Side += 2)
		{
			const float S = (float)Side;
			const FVector2D Root = G.At(7.f * S, -15.f), Tip = G.At(46.f * S, -19.f), Elbow = G.At(24.f * S, -21.f);
			const FVector2D Trail = G.At(31.f * S, 3.f), Back = G.At(7.f * S, 6.f);
			const FVector2D Tri[6] = { Root, Tip, Trail, Root, Trail, Back };
			P.Tris(TArrayView<const FVector2D>(Tri, 6), Fill);
			const FVector2D Arm[3] = { Root, Elbow, Tip };
			P.Lines(TArrayView<const FVector2D>(Arm, 3), Edge, 1.5f);
			const FVector2D Hem[3] = { Tip, Trail, Back };
			P.Lines(TArrayView<const FVector2D>(Hem, 3), FDragonUIStyle::WithAlpha(Edge, 0.6f), 1.f);
		}
		// Body: an ellipse along the spine.
		constexpr int32 N = 12;
		FVector2D Body[N];
		for (int32 i = 0; i < N; ++i)
		{
			const float A = i / (float)N * 2.f * UE_PI;
			Body[i] = G.At(FMath::Cos(A) * 7.5f, -4.f + FMath::Sin(A) * 18.f);
		}
		P.Poly(TArrayView<const FVector2D>(Body, N), Fill);
		P.Lines(TArrayView<const FVector2D>(Body, N), Edge, 1.2f, true);
		// Neck, head, tail and its fin.
		const FVector2D N0 = G.At(0.f, -21.f), N1 = G.At(0.f, -33.f);
		P.Line(N0.X, N0.Y, N1.X, N1.Y, Edge, 3.f * G.U);
		const FVector2D Head[5] = { G.At(0.f, -45.f), G.At(4.5f, -38.f), G.At(3.f, -33.f), G.At(-3.f, -33.f), G.At(-4.5f, -38.f) };
		P.Poly(TArrayView<const FVector2D>(Head, 5), Edge);
		const FVector2D Tail[4] = { G.At(0.f, 13.f), G.At(1.5f, 24.f), G.At(-1.5f, 35.f), G.At(0.f, 43.f) };
		P.Lines(TArrayView<const FVector2D>(Tail, 4), Edge, 2.f);
		const FVector2D Fin = G.At(0.f, 45.f);
		P.Diamond(Fin.X, Fin.Y, 3.5f * G.U, Edge, true);
	}

	/** A net: a diamond (hand net) or a square (throw-net) with a cross-hatch, filled to its integrity. */
	void NetGlyph(FDragonPainter& P, const FVector2D& C, float R, bool bSquare, float Integrity01, const FLinearColor& Col)
	{
		FVector2D Pts[4];
		if (bSquare)
		{
			Pts[0] = C + FVector2D(-R, -R); Pts[1] = C + FVector2D(R, -R); Pts[2] = C + FVector2D(R, R); Pts[3] = C + FVector2D(-R, R);
		}
		else
		{
			Pts[0] = C + FVector2D(0.f, -R); Pts[1] = C + FVector2D(R, 0.f); Pts[2] = C + FVector2D(0.f, R); Pts[3] = C + FVector2D(-R, 0.f);
		}
		// The fill drains top-down as the net weakens (what is left is what still holds).
		const float F = FMath::Clamp(Integrity01, 0.f, 1.f);
		if (F > 0.02f)
		{
			P.PushClip(FSlateRect(C.X - R - 1.f, C.Y + R - 2.f * R * F, C.X + R + 1.f, C.Y + R + 1.f));
			P.Poly(TArrayView<const FVector2D>(Pts, 4), FDragonUIStyle::WithAlpha(Col, 0.45f));
			P.PopClip();
		}
		P.Lines(TArrayView<const FVector2D>(Pts, 4), FDragonUIStyle::Color(EDragonColor::Shadow), 3.f, true);
		P.Lines(TArrayView<const FVector2D>(Pts, 4), Col, 1.5f, true);
		// The mesh: two cords each way, parallel to the edges.
		for (int32 k = 1; k <= 2; ++k)
		{
			const float T = k / 3.f;
			const FVector2D A0 = Pts[0] + (Pts[1] - Pts[0]) * T, A1 = Pts[3] + (Pts[2] - Pts[3]) * T;
			const FVector2D B0 = Pts[0] + (Pts[3] - Pts[0]) * T, B1 = Pts[1] + (Pts[2] - Pts[1]) * T;
			P.Line(A0.X, A0.Y, A1.X, A1.Y, FDragonUIStyle::WithAlpha(Col, 0.8f), 1.f);
			P.Line(B0.X, B0.Y, B1.X, B1.Y, FDragonUIStyle::WithAlpha(Col, 0.8f), 1.f);
		}
	}
}

void FHudBindCords::Tick(const FHudCtx& Ctx)
{
	const FUiHuntView& H = Ctx.F().Hunt;
	const bool bAny = H.bActive && H.Restraints.Num() > 0;
	Shown.Tick(Ctx.Dt, bAny ? 1.f : 0.f, FDragonUIStyle::Motion(EDragonMotion::HudIn), 0.3f);

	// A new restraint's glyph fades in (the eye catches the change); shed ones leave with the restraint.
	const float In = FDragonUIStyle::Motion(EDragonMotion::Small);
	for (const FUiRestraintGlyph& G : H.Restraints)
	{
		float& F = GlyphFade.FindOrAdd(GlyphKey(G));
		F = FMath::Min(1.f, F + Ctx.Dt / FMath::Max(In, 1e-3f));
	}
	if (GlyphFade.Num() > H.Restraints.Num())
		for (auto It = GlyphFade.CreateIterator(); It; ++It)
		{
			bool bLive = false;
			for (const FUiRestraintGlyph& G : H.Restraints) if (GlyphKey(G) == It.Key()) { bLive = true; break; }
			if (!bLive) It.RemoveCurrent();
		}
}

void FHudBindCords::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned CordsX(TEXT("Hunt.CordsX"), 1580.f);
	static FDragonTuned CordsY(TEXT("Hunt.CordsY"), 1000.f);
	static FDragonTuned CordsPx(TEXT("Hunt.CordsPx"), 96.f);

	const FUiHuntView& H = Ctx.F().Hunt;
	if (Shown.Value <= 0.003f || !H.bActive) return;
	// With the condition cluster; raised to full while he is held (it is the "where" of the danger).
	float A = Ctx.Alpha(EHudElement::Condition);
	if (H.bBound) A = 1.f;
	A *= Shown.Value;
	if (A <= 0.003f) return;
	P.PushAlpha(A);

	const float Px = CordsPx.Get();
	FGrid G;
	G.U = Px / 96.f;
	G.CX = Ctx.FromRight(CordsX.Get()) - Px * 0.5f;
	G.CY = Ctx.FromBottom(CordsY.Get()) - Px * 0.5f;

	// A soft dark seat so the silhouette holds over snow.
	P.SoftEllipse(G.CX, G.CY, Px * 0.62f, Px * 0.55f, FLinearColor(0.f, 0.f, 0.f, 0.32f));
	Silhouette(P, G, FDragonUIStyle::Color(EDragonColor::Mist, 0.18f), FDragonUIStyle::Color(EDragonColor::Mist, 0.65f));

	// Nearly pinned: the glyphs go Madder (the cords beside them do the same at 8 of 10).
	const FLinearColor Rope = FMath::Lerp(FDragonUIStyle::Color(EDragonColor::Rope), FDragonUIStyle::Color(EDragonColor::Madder),
		H.Bind01 >= 0.8f ? 1.f : 0.f);
	const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
	const FLinearColor Shadow = FDragonUIStyle::Color(EDragonColor::Shadow);

	int32 SameSpot[(int32)EUiAttach::Count] = {};
	for (const FUiRestraintGlyph& Gl : H.Restraints)
	{
		const float* Fade = GlyphFade.Find(GlyphKey(Gl));
		const float GA = Fade ? *Fade : 1.f;
		const FLinearColor Col = FDragonUIStyle::WithAlpha(Rope, GA);
		const int32 WhereIdx = FMath::Clamp((int32)Gl.Where, 0, (int32)EUiAttach::Count - 1);
		// A second net on the same wing sits a little further out, so both show.
		const int32 Stack = SameSpot[WhereIdx]++;
		FVector2D Pt = AttachPoint(Gl.Where);
		if (Stack > 0) Pt += FVector2D(Gl.Where == EUiAttach::WingL ? -8.f : 8.f, 5.f) * (float)Stack;
		const FVector2D C = G.At(Pt.X, Pt.Y);
		float BiteR = 11.f * G.U;

		switch ((ERestraintKind)Gl.Kind)
		{
		case ERestraintKind::HandNet:
			NetGlyph(P, C, 9.f * G.U, false, Gl.Integrity01, Col);
			break;
		case ERestraintKind::ThrowNet:
			NetGlyph(P, C, 17.f * G.U, true, Gl.Integrity01, Col);
			BiteR = 20.f * G.U;
			break;
		case ERestraintKind::Hobble:
		{
			// The wing-strap across the roots, knotted at each end; it thins as it is bitten through.
			const FVector2D L = G.At(-13.f, -13.f), R = G.At(13.f, -13.f);
			const float Th = FMath::Lerp(1.5f, 4.f, FMath::Clamp(Gl.Integrity01, 0.f, 1.f)) * G.U;
			P.Line(L.X, L.Y, R.X, R.Y, FDragonUIStyle::WithAlpha(Shadow, GA), Th + 2.f);
			P.Line(L.X, L.Y, R.X, R.Y, Col, Th);
			P.Diamond(L.X, L.Y, 3.f * G.U, Col, true);
			P.Diamond(R.X, R.Y, 3.f * G.U, Col, true);
			break;
		}
		case ERestraintKind::Jesses:
		{
			const FVector2D L = C + FVector2D(-5.f, 1.f) * G.U, R = C + FVector2D(5.f, 1.f) * G.U;
			P.Line(L.X, L.Y, R.X, R.Y, Col, 1.5f);
			P.Ring(L.X, L.Y, 3.f * G.U, Col, 1.6f);
			P.Ring(R.X, R.Y, 3.f * G.U, Col, 1.6f);
			break;
		}
		case ERestraintKind::Hood:
		{
			// The hood over the head, with the crest knot on top.
			const FVector2D Cap[5] = { G.At(0.f, -47.f), G.At(6.f, -39.f), G.At(4.5f, -32.f), G.At(-4.5f, -32.f), G.At(-6.f, -39.f) };
			P.Poly(TArrayView<const FVector2D>(Cap, 5), Col);
			P.Lines(TArrayView<const FVector2D>(Cap, 5), FDragonUIStyle::WithAlpha(Shadow, GA), 1.f, true);
			const FVector2D Crest = G.At(0.f, -49.f);
			P.Diamond(Crest.X, Crest.Y, 2.5f * G.U, Col, true);
			break;
		}
		default:
			P.Diamond(C.X, C.Y, 5.f * G.U, Col, false, 1.5f);
			break;
		}

		if (Gl.Bite01 > 0.f)
		{
			// Biting through: an Ember arc fills clockwise from the top.
			const float B = FMath::Clamp(Gl.Bite01, 0.f, 1.f);
			P.Arc(C.X, C.Y, BiteR, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI, FDragonUIStyle::WithAlpha(Shadow, GA), 3.f);
			P.Arc(C.X, C.Y, BiteR, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI * B, FDragonUIStyle::WithAlpha(Ember, GA), 2.f);
		}
	}
	P.PopAlpha();
}
