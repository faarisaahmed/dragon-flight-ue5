#include "UI/Hud/DragonHudHunt.h"

#include "DragonIds.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUISound.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"
#include "UI/Hud/DragonHudModules.h"

// SYS_UI §6.6: the struggle, drawn as rope. Snared (in the air): a ring of rope with three knots that
// drains as the snare runs out; each thrash the right way unties a knot. Pinned (on the ground): a
// bigger ring with the Madder bind arc closing on it and the chips of what he can do. The last
// struggle and the cart's rock: the ring with the chant's beat as a pulsing knot and the heave marks.
// Always drawn (it survives HUD mode Off), never under a cutscene.

namespace
{
	constexpr float FibreS = 0.2f;           // a knot unravels into three fibres over 200 ms
	constexpr float SnapOpenS = 0.3f;        // the ring snaps open and fades when the struggle ends

	FString Str(const TCHAR* Key, const TCHAR* Fallback)
	{
		const FName K(Key);
		return FDragonStrings::Find(K) ? FDragonStrings::Get(K).ToString() : FString(Fallback);
	}

	/** Knot k of N on the ring, from the top, clockwise (painter angles: 0 = right). */
	float KnotAngle(int32 K, int32 N) { return -UE_HALF_PI + K * (2.f * UE_PI / FMath::Max(N, 1)); }

	/** The rope: a dark bed, the cord, and a lighter twist line on top (reads as rope, not as a UI arc). */
	void RopeArc(FDragonPainter& P, float CX, float CY, float R, float A0, float A1, const FLinearColor& C, float Thick)
	{
		if (A1 - A0 < 0.01f) return;
		P.Arc(CX, CY, R, A0, A1, FDragonUIStyle::Color(EDragonColor::Shadow, C.A), Thick + 3.f);
		P.Arc(CX, CY, R, A0, A1, C, Thick);
		P.Arc(CX, CY, R - Thick * 0.25f, A0, A1, FDragonUIStyle::WithAlpha(FLinearColor(1.f, 0.95f, 0.85f, 1.f), 0.25f * C.A), 1.f);
	}

	/** Left or right arrowhead (the ◄ ► of the thrash chip). */
	void Side(FDragonPainter& P, float CX, float CY, float S, int32 Dir, const FLinearColor& C)
	{
		const FVector2D Tri[3] = { FVector2D(CX + Dir * S, CY), FVector2D(CX - Dir * S * 0.6f, CY - S), FVector2D(CX - Dir * S * 0.6f, CY + S) };
		P.Tris(TArrayView<const FVector2D>(Tri, 3), C);
	}

	/** "[A] ◄ ► [D]": the expected side glows Ember at the reversal moment. Returns the drawn width. */
	float ThrashChip(FDragonPainter& P, float CX, float Y, float GlyphPx, int8 Expect, bool bHold, const FString& HoldStr)
	{
		const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
		const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
		if (bHold)
		{
			// Hold-assist: hold either turn key; the chip says so instead of asking for the alternation.
			const FVector2D TS = P.Measure(HoldStr, EDragonType::Small);
			const float W = (float)TS.X + 8.f + GlyphPx;
			const float X0 = CX - W * 0.5f;
			P.Txt(HoldStr, X0, Y + (GlyphPx - (float)TS.Y) * 0.5f, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Frost), 0.f, EDragonTextFx::Outline);
			P.Glyph(EDragonAction::TurnLeft, X0 + (float)TS.X + 8.f, Y, GlyphPx, Mist);
			return W;
		}
		const float Gap = 10.f, Arrow = GlyphPx * 0.32f;
		const float MidY = Y + GlyphPx * 0.5f;
		const FLinearColor LC = Expect < 0 ? Ember : Mist, RC = Expect > 0 ? Ember : Mist;
		Side(P, CX - Gap - Arrow * 0.4f, MidY, Arrow, -1, LC);
		Side(P, CX + Gap + Arrow * 0.4f, MidY, Arrow, 1, RC);
		P.Glyph(EDragonAction::TurnLeft, CX - Gap - Arrow * 1.6f - 6.f, Y, GlyphPx, LC, 1.f);
		P.Glyph(EDragonAction::TurnRight, CX + Gap + Arrow * 1.6f + 6.f, Y, GlyphPx, RC, 0.f);
		return 2.f * (Gap + Arrow * 1.6f + 6.f + GlyphPx * 1.5f);
	}
}

void FHudStruggle::Tick(const FHudCtx& Ctx)
{
	const FUiHuntView& H = Ctx.F().Hunt;
	const FUiStruggleView& S = H.Struggle;
	const bool bObjective = H.bCaptive && !H.CaptiveObjective.IsEmpty();
	const bool bOn = H.bActive && (S.Mode != FUiStruggleView::EMode::None || bObjective);
	Shown.Tick(Ctx.Dt, bOn ? 1.f : 0.f, FDragonUIStyle::Motion(EDragonMotion::HudIn), SnapOpenS);

	if (S.Mode != LastMode && S.Mode != FUiStruggleView::EMode::None)
	{
		// A new struggle starts with every knot tied; the old one's fade keeps its own shape (LastMode).
		LastMode = S.Mode;
		LastKnotsLeft = S.KnotsLeft;
		KnotUntiedAt = -1.0;
	}
	if (S.Mode == FUiStruggleView::EMode::Snared && S.KnotsLeft < LastKnotsLeft)
	{
		// A knot came undone: the fibres burst and the rope creaks (UI click; the rumble is gameplay's).
		KnotUntiedAt = Ctx.Now;
		if (Ctx.WorldContext) DragonUISfx::Play(Ctx.WorldContext, EUiSfx::Step);
	}
	if (S.Mode != FUiStruggleView::EMode::None) LastKnotsLeft = S.KnotsLeft;
	else if (Shown.Value <= 0.f) LastMode = FUiStruggleView::EMode::None;

	// Chip labels are copied only when they change (no per-frame string work in Paint).
	if (ChipStr.Num() != S.Chips.Num()) ChipStr.SetNum(S.Chips.Num());
	for (int32 i = 0; i < S.Chips.Num(); ++i)
	{
		const FString& L = S.Chips[i].Label.ToString();
		if (!ChipStr[i].Equals(L, ESearchCase::CaseSensitive)) ChipStr[i] = L;
	}
}

bool FHudStruggle::IsAnimating() const
{
	return (KnotUntiedAt >= 0.0 && DragonUINow() - KnotUntiedAt < FibreS) || (Shown.Value > 0.f && Shown.Value < 1.f);
}

void FHudStruggle::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned SnareRingPx(TEXT("Hunt.SnareRingPx"), 100.f);
	static FDragonTuned PinRingPx(TEXT("Hunt.PinRingPx"), 120.f);   // 60 % of round 1's, below him: the nets must show
	static FDragonTuned StruggleY(TEXT("Hunt.StruggleY"), 0.80f);
	static FDragonTuned ChipGlyphPx(TEXT("Hunt.ChipGlyphPx"), 24.f);
	static FDragonTuned ChipGap(TEXT("Hunt.ChipGap"), 22.f);
	static FDragonTuned RopeThick(TEXT("Hunt.RopeThick"), 4.f);
	static FDragonTuned ObjectiveGap(TEXT("Hunt.CaptiveObjectiveGap"), 40.f);

	const FUiHudFrame& F = Ctx.F();
	const FUiHuntView& H = F.Hunt;
	if (Shown.Value <= 0.003f || !H.bActive || F.Cinema.bScene) return;
	P.PushAlpha(Shown.Value);

	// Fixed words, looked up once (the strings do not change while the game runs).
	static const FString HeaveStr = Str(TEXT("ui.hunt.struggle.heave"), TEXT("HEAVE"));
	static const FString HoldStr = Str(TEXT("ui.hunt.struggle.hold"), TEXT("Hold"));

	const FUiStruggleView& S = H.Struggle;
	const FUiStruggleView::EMode Mode = S.Mode != FUiStruggleView::EMode::None ? S.Mode : LastMode;
	const bool bLive = S.Mode != FUiStruggleView::EMode::None;
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const float CX = Ctx.CentreX();
	const float CY = (float)Ctx.Size.Y * StruggleY.Get();
	const float Th = RopeThick.Get();
	const float GPx = ChipGlyphPx.Get();
	const FLinearColor Rope = FDragonUIStyle::Color(EDragonColor::Rope);
	const FLinearColor Madder = FDragonUIStyle::Color(EDragonColor::Madder);
	const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Shadow = FDragonUIStyle::Color(EDragonColor::Shadow);

	const float R = (Mode == FUiStruggleView::EMode::Snared ? SnareRingPx.Get() : PinRingPx.Get()) * 0.5f;

	// The captive objective line above the ring (captivity has no objective tracker of its own).
	if (H.bCaptive && !H.CaptiveObjective.IsEmpty())
	{
		const float OY = Mode == FUiStruggleView::EMode::None ? CY - 12.f : CY - R - ObjectiveGap.Get();
		P.Txt(H.CaptiveObjective.ToString(), CX, OY - 14.f, EDragonType::H3, Frost, 0.5f, EDragonTextFx::Outline);
	}

	if (Mode == FUiStruggleView::EMode::None)
	{
		P.PopAlpha();
		return;
	}

	if (!bLive)
	{
		// Ended: the ring snaps open at the top and the gap widens as it fades (300 ms).
		const float T = 1.f - Shown.Value;
		const float Gap = FMath::Lerp(0.2f, 1.6f, DragonEase::Out(T));
		RopeArc(P, CX, CY, R, -UE_HALF_PI + Gap, -UE_HALF_PI + 2.f * UE_PI - Gap, Rope, Th);
		P.PopAlpha();
		return;
	}

	switch (Mode)
	{
	case FUiStruggleView::EMode::Snared:
	{
		// The rope drains clockwise from the top with the snare's time; a faint track shows the whole.
		const float Left = FMath::Clamp(S.Ring01, 0.f, 1.f);
		P.Ring(CX, CY, R, FDragonUIStyle::WithAlpha(Shadow, 0.6f), Th + 3.f);
		P.Ring(CX, CY, R, FLinearColor(1.f, 1.f, 1.f, 0.10f), 1.f);
		RopeArc(P, CX, CY, R, -UE_HALF_PI + 2.f * UE_PI * (1.f - Left), -UE_HALF_PI + 2.f * UE_PI, Rope, Th);

		// Knots: tied ones are filled knots; untied ones leave an empty diamond (shape, not colour).
		const int32 N = FMath::Clamp(S.Knots, 1, 6);
		for (int32 k = 0; k < N; ++k)
		{
			const float A = KnotAngle(k, N);
			const float KX = CX + FMath::Cos(A) * R, KY = CY + FMath::Sin(A) * R;
			if (k < S.KnotsLeft)
			{
				P.Disc(KX, KY, 7.f, Shadow, 12);
				P.Knot(KX, KY, 16.f, Rope, FMath::RadiansToDegrees(A));
			}
			else P.Diamond(KX, KY, 4.f, FDragonUIStyle::WithAlpha(Mist, 0.5f), false, 1.f);
		}
		// The last untie: three fibres spring out of the knot and fade over 200 ms.
		if (KnotUntiedAt >= 0.0 && S.KnotsLeft >= 0 && S.KnotsLeft < N)
		{
			const float Age = (float)(Ctx.Now - KnotUntiedAt);
			if (Age < FibreS)
			{
				const float T = Age / FibreS;
				const float A = KnotAngle(S.KnotsLeft, N);
				const float KX = CX + FMath::Cos(A) * R, KY = CY + FMath::Sin(A) * R;
				for (int32 f = -1; f <= 1; ++f)
				{
					const float FA = A + f * 0.55f;
					const float L = (bReduced ? 10.f : FMath::Lerp(4.f, 16.f, T));
					P.Line(KX, KY, KX + FMath::Cos(FA) * L, KY + FMath::Sin(FA) * L, FDragonUIStyle::WithAlpha(Rope, 1.f - T), 1.5f);
				}
			}
		}
		ThrashChip(P, CX, CY + R + 14.f, GPx, S.ExpectNext, S.bHoldAssist, HoldStr);
		break;
	}
	case FUiStruggleView::EMode::Pinned:
	{
		// The bind arc closes clockwise and the ring draws in as capture nears.
		const float B = FMath::Clamp(S.Ring01, 0.f, 1.f);
		const float RR = R * (1.f - 0.08f * B);
		P.Ring(CX, CY, RR, FDragonUIStyle::WithAlpha(Shadow, 0.6f), Th + 3.f);
		RopeArc(P, CX, CY, RR, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI, FDragonUIStyle::WithAlpha(Rope, 0.55f), Th * 0.7f);
		if (B > 0.f)
		{
			P.Arc(CX, CY, RR - Th - 3.f, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI * B, FDragonUIStyle::WithAlpha(Shadow, 0.8f), 7.f);
			P.Arc(CX, CY, RR - Th - 3.f, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI * B, Madder, 4.f);
			// The arc's head: a tick across it, so its end reads without the colour.
			const float A = -UE_HALF_PI + 2.f * UE_PI * B;
			const FVector2D D(FMath::Cos(A), FMath::Sin(A));
			const FVector2D T0 = FVector2D(CX, CY) + D * (RR - Th - 9.f), T1 = FVector2D(CX, CY) + D * (RR - Th + 3.f);
			P.Line(T0.X, T0.Y, T1.X, T1.Y, Madder, 2.f);
		}
		break;
	}
	case FUiStruggleView::EMode::LastStruggle:
	case FUiStruggleView::EMode::Rock:
	{
		// The ring, the progress inside it, and the chant: a knot at the top pulsing on the beat.
		P.Ring(CX, CY, R, FDragonUIStyle::WithAlpha(Shadow, 0.6f), Th + 3.f);
		RopeArc(P, CX, CY, R, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI, Rope, Th);
		const float Pr = FMath::Clamp(S.Ring01, 0.f, 1.f);
		if (Pr > 0.f)
			P.Arc(CX, CY, R - Th - 4.f, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI * Pr, FDragonUIStyle::WithAlpha(Frost, 0.55f), 1.5f);

		const bool bBeat = S.Mode == FUiStruggleView::EMode::LastStruggle || S.Needed > 0;
		if (bBeat)
		{
			// The beat swells toward the heave and lands on it (scale within 1.04 x the 1.25 knot).
			const float Ph = FMath::Clamp(S.BeatPhase01, 0.f, 1.f);
			const float Swell = bReduced ? 0.f : FMath::Pow(Ph, 3.f);
			const float KPx = 22.f * (1.f + 0.04f * Swell) * (S.bHeaveNow ? 1.25f : 1.f);
			const float KY = CY - R;
			P.Disc(CX, KY, KPx * 0.45f, Shadow, 14);
			P.Knot(CX, KY, KPx, S.bHeaveNow ? Ember : Rope);
			if (S.bHeaveNow)
			{
				P.Ring(CX, KY, KPx * 0.75f, Ember, 2.f);
				P.Txt(S.bHoldAssist ? HoldStr : HeaveStr, CX, CY - 10.f, EDragonType::H3, Ember, 0.5f, EDragonTextFx::Outline);
			}
		}

		// Heave marks: filled for each won, an Ember outline on the next one, hollow after it.
		const int32 Need = FMath::Clamp(S.Needed, 0, 6);
		if (Need > 0)
		{
			const float Sp = 22.f, MY = CY + R * 0.5f;
			const float X0 = CX - Sp * (Need - 1) * 0.5f;
			for (int32 i = 0; i < Need; ++i)
			{
				const float MX = X0 + i * Sp;
				if (i < S.Successes)
				{
					P.Diamond(MX, MY, 7.f, Shadow, true);
					P.Diamond(MX, MY, 6.f, FDragonUIStyle::Color(EDragonColor::Moss), true);
				}
				else P.Diamond(MX, MY, 6.f, i == S.Successes ? Ember : FDragonUIStyle::WithAlpha(Mist, 0.6f), false, i == S.Successes ? 2.f : 1.2f);
			}
		}
		break;
	}
	default: break;
	}

	// Chips round the ring (Pinned, Rock): Thrash on the left, the rest down the right side, each with
	// its glyph and its own cooldown arc. Not ready: Faint words and a hollow cap.
	if (S.Mode != FUiStruggleView::EMode::Snared && S.Chips.Num() > 0)
	{
		const float Faint = 0.45f;
		int32 RightIdx = 0;
		for (int32 i = 0; i < FMath::Min(S.Chips.Num(), 3); ++i)
		{
			const FUiStruggleChip& Ch = S.Chips[i];
			static const FString NoLabel;
			const FString& Label = ChipStr.IsValidIndex(i) ? ChipStr[i] : NoLabel;
			const bool bLeft = i == 0;
			const float Y = bLeft ? CY - GPx * 0.5f : CY - R * 0.45f + RightIdx++ * (GPx + ChipGap.Get());
			const float Edge = bLeft ? CX - R - 22.f : CX + R + 22.f;
			const FLinearColor TC = Ch.bReady ? Frost : FDragonUIStyle::WithAlpha(Mist, Faint);
			const FLinearColor GC = Ch.bReady ? Mist : FDragonUIStyle::WithAlpha(Mist, Faint);
			EDragonAction Act = EDragonAction::Count;
			const bool bGlyph = !Ch.Action.IsNone() && FDragonActions::IdToEnum(Ch.Action, Act);
			const FVector2D TS = P.Measure(Label, EDragonType::Small);
			const float TY = Y + (GPx - (float)TS.Y) * 0.5f;
			float GlyphX = 0.f, GlyphW = 0.f;
			if (bLeft)
			{
				// Right-aligned toward the ring: "Thrash [A] ◄► [D]" reads into the ring. The alternation
				// needs both keys on the chip (it showed [A] alone).
				float X = Edge;
				if (bGlyph && Act == EDragonAction::TurnLeft)
				{
					const float Arrow = GPx * 0.3f, MidY = Y + GPx * 0.5f;
					const FVector2D G2 = P.Glyph(EDragonAction::TurnRight, X, Y, GPx, GC, 1.f);
					X -= (float)G2.X + 5.f + Arrow * 0.6f;
					Side(P, X, MidY, Arrow, 1, GC);
					X -= Arrow * 1.5f;
					Side(P, X, MidY, Arrow, -1, GC);
					X -= Arrow * 0.6f + 5.f;
					const FVector2D G = P.Glyph(EDragonAction::TurnLeft, X, Y, GPx, GC, 1.f);
					GlyphW = (float)G.X;
					GlyphX = X - GlyphW;
					X -= GlyphW + 8.f;
				}
				else if (bGlyph)
				{
					const FVector2D G = P.Glyph(Act, X, Y, GPx, GC, 1.f);
					GlyphW = (float)G.X;
					GlyphX = X - GlyphW;
					X -= GlyphW + 8.f;
				}
				P.Txt(Label, X, TY, EDragonType::Small, TC, 1.f, EDragonTextFx::Outline);
			}
			else
			{
				float X = Edge;
				if (bGlyph)
				{
					const FVector2D G = P.Glyph(Act, X, Y, GPx, GC, 0.f);
					GlyphW = (float)G.X;
					GlyphX = X;
					X += GlyphW + 8.f;
				}
				P.Txt(Label, X, TY, EDragonType::Small, TC, 0.f, EDragonTextFx::Outline);
			}
			// The chip's cooldown (or the bite's progress): an arc round its glyph.
			if (bGlyph && Ch.Cooldown01 > 0.f)
			{
				const float GCX = GlyphX + GlyphW * 0.5f, GCY = Y + GPx * 0.5f, GR = FMath::Max(GlyphW, GPx) * 0.5f + 5.f;
				P.Arc(GCX, GCY, GR, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI * FMath::Clamp(Ch.Cooldown01, 0.f, 1.f), Ember, 2.f);
			}
		}
	}
	P.PopAlpha();
}
