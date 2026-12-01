#include "UI/Hud/DragonHudModules.h"

#include "DragonPrompts.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"
#include "UI/Widgets/DragonWidgetCommon.h"

namespace
{
	float PromptPx() { static FDragonTuned V(TEXT("Prompt.Px"), 19.f); return V.Get(); }
	float PromptPadX() { static FDragonTuned V(TEXT("Prompt.PadX"), 18.f); return V.Get(); }
	float PromptCapGap() { static FDragonTuned V(TEXT("Prompt.CapGap"), 22.f); return V.Get(); }
}

void FHudPrompts::Tick(const FHudCtx& Ctx)
{
	const FUiPromptView& Pv = Ctx.F().Prompts;
	const bool bHas = Pv.bHasPrimary && !Pv.Primary.Text.IsEmpty();
	if (bHas)
	{
		// A new message rises in; a filling hold or a re-push of the same words does not.
		if (Pv.Serial != LastSerial)
		{
			LastSerial = Pv.Serial;
			ChangedAt = Ctx.Now;
		}
		Last = Pv;      // kept while it fades out (180 ms in, 300 ms out)
	}
	Shown.Tick(Ctx.Dt, bHas ? 1.f : 0.f, FDragonUIStyle::Motion(EDragonMotion::HudIn), 0.3f);
	SecondaryShown.Tick(Ctx.Dt, (bHas && Pv.bHasSecondary && !Pv.Secondary.Text.IsEmpty()) ? 1.f : 0.f,
		FDragonUIStyle::Motion(EDragonMotion::HudIn), 0.3f);
}

void FHudPrompts::PaintPill(FDragonPainter& P, const FHudCtx& Ctx, const FDragonPrompt& Pr, float CX, float Y, float Scale, bool bPrimary) const
{
	const FString& Text = Pr.Text.ToString();
	if (Text.IsEmpty()) return;
	const float Px = PromptPx() * Scale;
	const FVector2D TextSz = P.Measure(Text, EDragonType::BodyStrong, Px);

	EDragonAction Action = EDragonAction::Count;
	// An action with no key on the device in use (Land on a pad) shows its words alone: a blank or
	// dashed cap in the middle of the screen would only say "something is missing" (round 2, item 5).
	const bool bGlyph = !Pr.Action.IsNone() && FDragonActions::IdToEnum(Pr.Action, Action)
		&& FDragonActions::Get().PrimaryKey(Action, DragonWidgets::GlyphDevice()).IsValid();
	float& CachedGlyphW = GlyphW[bPrimary ? 0 : 1];
	const float GlyphPx = Px * 1.3f;
	const float GW = bGlyph ? FMath::Max(CachedGlyphW, GlyphPx) : 0.f;
	const float ContentW = (bGlyph ? GW + 8.f * Scale : 0.f) + (float)TextSz.X;

	const float PadX = PromptPadX() * Scale, CapGap = PromptCapGap() * Scale;
	const float X0 = CX - ContentW * 0.5f - CapGap - PadX;
	const float W = ContentW + 2.f * (CapGap + PadX);
	const float H = (float)TextSz.Y + 16.f * Scale;
	const float Y0 = Y - 8.f * Scale;
	const float MidY = Y + (float)TextSz.Y * 0.5f;

	// The pill: black @ 0.55 with soft ends instead of hard box edges (0.32 vanished over a bright
	// ground: round 1, item 16).
	static FDragonTuned PillA(TEXT("Prompt.FillA"), 0.55f);
	const FLinearColor Fill(0.f, 0.f, 0.f, PillA.Get());
	const FLinearColor Clear(0.f, 0.f, 0.f, 0.f);
	const float Fade = FMath::Min(24.f * Scale, W * 0.25f);
	P.RectH(X0, Y0, Fade, H, Clear, Fill);
	P.Rect(X0 + Fade, Y0, W - 2.f * Fade, H, Fill);
	P.RectH(X0 + W - Fade, Y0, Fade, H, Fill, Clear);

	// Hold progress: an Ember hairline fills along the bottom edge, over a faint track.
	if (Pr.Hold >= 0.f)
	{
		const float L = X0 + Fade, R = X0 + W - Fade, HY = Y0 + H - 1.5f;
		P.Line(L, HY, R, HY, FLinearColor(1.f, 1.f, 1.f, 0.12f), 1.f);
		P.Line(L, HY, L + (R - L) * FMath::Clamp(Pr.Hold, 0.f, 1.f), HY, FDragonUIStyle::Color(EDragonColor::Ember), 2.f * Scale);
	}

	// Bronze diamond caps; blocked: the left cap turns Madder and hollow (shape too, not colour alone).
	const float CapR = 3.5f * Scale;
	const float LCX = CX - ContentW * 0.5f - CapGap, RCX = CX + ContentW * 0.5f + CapGap;
	if (Pr.bBlocked)
	{
		P.Diamond(LCX, MidY, CapR + 1.f, FDragonUIStyle::Color(EDragonColor::Madder), true);
		P.Diamond(LCX, MidY, 1.4f * Scale, FLinearColor(0.f, 0.f, 0.f, 0.85f), true);
	}
	else P.Diamond(LCX, MidY, CapR, FDragonUIStyle::Color(EDragonColor::Bronze), true);
	P.Diamond(RCX, MidY, CapR, FDragonUIStyle::Color(EDragonColor::Bronze), true);

	float X = CX - ContentW * 0.5f;
	const FLinearColor TextC = Pr.bBlocked ? FDragonUIStyle::Color(EDragonColor::Mist) : FDragonUIStyle::Color(EDragonColor::Frost);
	if (bGlyph)
	{
		// The action's own glyph on the device in use (keycap with the live key, or the pad button).
		// One hold indicator only: the pill's Ember underline (round 2, item 5), no mark under the cap.
		const FVector2D G = P.Glyph(Action, X, MidY - GlyphPx * 0.5f, GlyphPx, TextC, 0.f, false);
		CachedGlyphW = (float)G.X;
		X += FMath::Max((float)G.X, GW) + 8.f * Scale;
	}
	P.Txt(Text, X, Y, EDragonType::BodyStrong, TextC, 0.f, EDragonTextFx::Outline, Px);

	// Why it is blocked, under the primary pill only, never below the 15 px floor: Frost words led by
	// a small Madder cap (the secondary's 15 x 0.7 = 10.5 px reason was unreadable: round 1, item 16).
	if (bPrimary && Pr.bBlocked && !Pr.Reason.IsEmpty())
	{
		const FString Reason = Pr.Reason.ToString();
		const float RPx = FMath::Max(15.f * Scale, 15.f);
		const FVector2D RS = P.Measure(Reason, EDragonType::Small, RPx);
		const float RY = Y0 + H + 6.f * Scale;
		const float RX = CX - (float)RS.X * 0.5f + 7.f;
		P.Diamond(RX - 11.f, RY + (float)RS.Y * 0.5f, 3.f, FDragonUIStyle::Color(EDragonColor::Madder), true);
		P.Txt(Reason, RX, RY, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Frost), 0.f, EDragonTextFx::Outline, RPx);
	}
	(void)Ctx;
}

void FHudPrompts::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned PromptY(TEXT("Prompt.Y"), 0.74f);
	static FDragonTuned SecondaryScale(TEXT("Prompt.SecondaryScale"), 0.7f);

	const float A = Ctx.Alpha(EHudElement::Prompts) * Shown.Value;
	if (A <= 0.003f || !Last.bHasPrimary) return;
	// The struggle ring's chips carry the verbs while they show: the restraint's own prompt line would say
	// them a third time (playtest round 2).
	static const FName RestraintSource(TEXT("restraint"));
	if (Last.Primary.Source == RestraintSource && Ctx.F().Hunt.Struggle.Chips.Num() > 0) return;
	P.PushAlpha(A);

	const float CX = Ctx.CentreX();
	float Y = (float)Ctx.Size.Y * PromptY.Get();
	{
		// Subtitles (and the speaker card above them) own the lower centre: the prompt stands clear
		// above that block rather than printing over a speaker's name. The block is estimated the way
		// FHudSubtitles lays it out (one row per line; a wrapped line only costs a little overlap).
		static FDragonTuned SubsBottomY(TEXT("Subs.BottomY"), 0.905f);
		static FDragonTuned SubsPad(TEXT("Subs.Pad"), 12.f);
		const FUiSubtitleView& Sv = Ctx.F().Subtitles;
		const bool bSubs = Ctx.Settings && Ctx.Settings->bSubtitles && Ctx.Alpha(EHudElement::Subtitles) > 0.003f;
		const int32 NLines = bSubs ? FMath::Min(Sv.Lines.Num(), 2) : 0;   // FHudSubtitles shows two lines at most
		// (The speaker card waits while a prompt shows: FHudSubtitles, round 2 item 20.)
		if (NLines > 0)
		{
			const float SubPx = FDragonUIStyle::SubtitlePx();
			const float Top = (float)Ctx.Size.Y * SubsBottomY.Get() - NLines * (SubPx * 1.3f + 6.f) - SubsPad.Get();
			// the primary pill, its reason line and the secondary under it
			const float Block = PromptPx() * 1.35f * (Last.bHasSecondary ? 2.2f : 1.f) + 16.f + (Last.bHasSecondary ? 28.f : 0.f)
				+ (Last.Primary.bBlocked && !Last.Primary.Reason.IsEmpty() ? 26.f : 0.f);
			Y = FMath::Min(Y, Top - 14.f - Block);
		}
	}
	const FVector2D Rise = DragonRise(Ctx.Now, ChangedAt);
	P.PushAlpha((float)Rise.Y);
	PaintPill(P, Ctx, Last.Primary, CX, Y + (float)Rise.X, 1.f, true);
	P.PopAlpha();

	// While the primary explains why it is blocked, the secondary waits: three stacked lines in the
	// centre of the screen were clutter (round 1, item 16).
	const bool bReasonShowing = Last.Primary.bBlocked && !Last.Primary.Reason.IsEmpty();
	if (Last.bHasSecondary && !bReasonShowing && SecondaryShown.Value > 0.003f)
	{
		// The secondary at 70 % under the primary (and under its reason line when blocked).
		const float Px = PromptPx();
		float Y2 = Y + Px * 1.35f + 16.f + 12.f;
		if (Last.Primary.bBlocked && !Last.Primary.Reason.IsEmpty()) Y2 += 15.f * 1.35f + 6.f;
		P.PushAlpha(SecondaryShown.Value * 0.85f);
		PaintPill(P, Ctx, Last.Secondary, CX, Y2, SecondaryScale.Get(), false);
		P.PopAlpha();
	}
	P.PopAlpha();
}
