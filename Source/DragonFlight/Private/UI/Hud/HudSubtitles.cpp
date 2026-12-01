#include "UI/Hud/DragonHudModules.h"

#include "DragonDialogue.h"
#include "DragonIds.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

namespace
{
	/** A filled rounded rectangle as one convex polygon (Subs.Radius corners, 4 points each). */
	void RoundRect(FDragonPainter& P, float X, float Y, float W, float H, float R, const FLinearColor& C)
	{
		R = FMath::Clamp(R, 0.f, FMath::Min(W, H) * 0.5f);
		if (R < 0.5f) { P.Rect(X, Y, W, H, C); return; }
		FVector2D Pts[16];
		const FVector2D Centres[4] = { FVector2D(X + W - R, Y + R), FVector2D(X + W - R, Y + H - R), FVector2D(X + R, Y + H - R), FVector2D(X + R, Y + R) };
		int32 N = 0;
		for (int32 c = 0; c < 4; ++c)
		{
			const float A0 = -UE_HALF_PI + c * UE_HALF_PI;
			for (int32 k = 0; k < 4; ++k)
			{
				const float A = A0 + UE_HALF_PI * k / 3.f;
				Pts[N++] = Centres[c] + FVector2D(FMath::Cos(A), FMath::Sin(A)) * R;
			}
		}
		P.Poly(TArrayView<const FVector2D>(Pts, N), C);
	}

	/** ‹ or ›: the speaker is off-screen that side. */
	void SideChevron(FDragonPainter& P, float X, float Y, int32 Side, const FLinearColor& C)
	{
		const float D = (float)Side;
		const FVector2D Pts[3] = { FVector2D(X - 4.f * D, Y - 7.f), FVector2D(X + 3.f * D, Y), FVector2D(X - 4.f * D, Y + 7.f) };
		P.Lines(TArrayView<const FVector2D>(Pts, 3), C, 2.f);
	}
}

void FHudSubtitles::Tick(const FHudCtx& Ctx)
{
	// Rows, speaker prefix and tag are made once per line (the dialogue system already split the
	// text at 42 characters with "\n"); paint only measures and draws.
	const TArray<FDragonSubtitle>& Lines = Ctx.F().Subtitles.Lines;
	if (DistantStr.IsEmpty()) DistantStr = FDragonStrings::Get(TEXT("ui.subtitle.distant")).ToString() + TEXT("  ");
	for (int32 i = 0; i < MaxLines; ++i)
	{
		if (!Lines.IsValidIndex(i))
		{
			LineIds[i] = NAME_None;
			RowCount[i] = 0;
			continue;
		}
		const FDragonSubtitle& L = Lines[i];
		const FString& Text = L.Text.ToString();
		if (LineIds[i] == L.LineId && RowCount[i] > 0 && !L.LineId.IsNone()) continue;
		LineIds[i] = L.LineId;
		FString Left, Right;
		if (Text.Split(TEXT("\n"), &Left, &Right))
		{
			Rows[i][0] = Left;
			Rows[i][1] = Right.Replace(TEXT("\n"), TEXT(" "));
			RowCount[i] = 2;
		}
		else
		{
			Rows[i][0] = Text;
			Rows[i][1].Reset();
			RowCount[i] = 1;
		}
		Who[i] = L.Speaker.IsEmpty() ? FString() : L.Speaker.ToString() + TEXT(":  ");
		TagStr[i] = L.Tag.IsEmpty() ? FString() : L.Tag.ToString() + TEXT("  ");
	}
}

void FHudSubtitles::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned BottomY(TEXT("Subs.BottomY"), 0.905f);
	static FDragonTuned MaxW(TEXT("Subs.MaxW"), 1000.f);
	static FDragonTuned Pad(TEXT("Subs.Pad"), 12.f);
	static FDragonTuned Radius(TEXT("Subs.Radius"), 4.f);
	static FDragonTuned LetterboxH(TEXT("Letterbox.H"), 0.11f);

	const FUiHudFrame& F = Ctx.F();
	const FUiSubtitleView& Sv = F.Subtitles;
	const FDragonUISettings* S = Ctx.Settings;
	const float A = Ctx.Alpha(EHudElement::Subtitles);
	if (A <= 0.003f || !S || !S->bSubtitles || (Sv.Lines.Num() == 0 && !Sv.bHasCard)) return;
	P.PushAlpha(A);

	const float H = (float)Ctx.Size.Y;
	const float CX = (float)Ctx.Size.X * 0.5f;
	// The Subtitle face at the setting's size (S/M/L/XL); the style multiplies by the text scale.
	const float BasePx = FDragonUIStyle::SubtitlePx() / FMath::Max(FDragonUIStyle::TextScale(), 0.1f);
	const float PadPx = Pad.Get();
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Faint = FDragonUIStyle::Color(EDragonColor::Faint);
	const int32 N = FMath::Min(Sv.Lines.Num(), (int32)MaxLines);

	// One line's size and widths: the Subtitle face, set smaller rather than run past Subs.MaxW.
	struct FLineLayout { float Px = 0.f, WhoW = 0.f, PrefixW = 0.f, RowsW = 0.f, BoxH = 0.f; };
	auto LayoutLine = [&](int32 i)
	{
		FLineLayout Lo;
		const FDragonSubtitle& L = Sv.Lines[i];
		const bool bWho = S->bSpeakerNames && !Who[i].IsEmpty();
		const bool bTag = !TagStr[i].IsEmpty();
		auto Widths = [&](float Size)
		{
			Lo.WhoW = bWho ? (float)P.Measure(Who[i], EDragonType::Subtitle, Size).X : 0.f;
			Lo.PrefixW = (L.bDistant ? (float)P.Measure(DistantStr, EDragonType::ProseItalic, Size * 0.8f).X : 0.f)
				+ (bTag ? (float)P.Measure(TagStr[i], EDragonType::ProseItalic, Size * 0.8f).X : 0.f);
			Lo.RowsW = 0.f;
			for (int32 r = 0; r < RowCount[i]; ++r)
				Lo.RowsW = FMath::Max(Lo.RowsW, (float)P.Measure(Rows[i][r], EDragonType::Subtitle, Size).X + (r == 0 ? Lo.PrefixW : 0.f));
		};
		Lo.Px = BasePx;
		Widths(Lo.Px);
		if (Lo.WhoW + Lo.RowsW > MaxW.Get())
		{
			Lo.Px *= FMath::Max(MaxW.Get() / (Lo.WhoW + Lo.RowsW), 0.75f);
			Widths(Lo.Px);
		}
		Lo.BoxH = RowCount[i] * Lo.Px * 1.3f + PadPx;
		return Lo;
	};

	// Inside a scene's letterbox the bottom bar is already black: the lines sit centred in it with no
	// box, instead of floating over the picture above an empty bar (round 1, item 17). While the bars
	// are still sliding in, the block rides just above the bar edge (SYS_UI §5.13).
	const float BarH = LetterboxH.Get() * H * F.Cinema.Letterbox01;
	const bool bInBar = F.Cinema.bScene && F.Cinema.Letterbox01 > 0.6f;
	float Y = H * BottomY.Get();
	if (F.Cinema.bScene && F.Cinema.Letterbox01 > 0.01f) Y = FMath::Min(Y, H - BarH - 24.f);
	// ONE box per block, as wide as its widest line, lines 6 px apart: a box per line at its own
	// width read as a stack of tags (round 2, item 20).
	constexpr float LineGap = 6.f;
	FLineLayout Layouts[MaxLines];
	float BlockW = 0.f, BlockH = 0.f, BlockA = 0.f;
	for (int32 i = 0; i < N; ++i)
	{
		if (RowCount[i] <= 0) continue;
		Layouts[i] = LayoutLine(i);
		BlockW = FMath::Max(BlockW, Layouts[i].WhoW + Layouts[i].RowsW + 2.f * PadPx);
		// Pad above the first line and below the last, LineGap between lines.
		BlockH += BlockH > 0.f ? Layouts[i].BoxH - PadPx + LineGap : Layouts[i].BoxH;
		BlockA = FMath::Max(BlockA, FMath::Clamp(Sv.Lines[i].Alpha, 0.f, 1.f));
	}
	if (bInBar) Y = H - BarH * 0.5f + BlockH * 0.5f;
	if (BlockH > 0.f)
	{
		// Black at the chosen opacity, 4 px corners (accessibility: 0 % turns it off). In the
		// letterbox bar there is no box: the bar is the backing.
		const float Bg = bInBar ? 0.f : FMath::Clamp(S->SubtitleBackground, 0.f, 1.f) * BlockA;
		if (Bg > 0.003f) RoundRect(P, CX - BlockW * 0.5f, Y - BlockH, BlockW, BlockH, Radius.Get(), FLinearColor(0.f, 0.f, 0.f, Bg));
		P.NextLayer();
	}

	float TextBottom = Y - PadPx * 0.5f;
	for (int32 i = N - 1; i >= 0; --i)   // newest at the bottom
	{
		const FDragonSubtitle& L = Sv.Lines[i];
		if (RowCount[i] <= 0) continue;
		const float LA = FMath::Clamp(L.Alpha, 0.f, 1.f);
		const bool bWho = S->bSpeakerNames && !Who[i].IsEmpty();
		const bool bTag = !TagStr[i].IsEmpty();

		const FLineLayout& Lo = Layouts[i];
		const float Px = Lo.Px, WhoW = Lo.WhoW, RowsW = Lo.RowsW;
		const float RowH = Px * 1.3f;
		const float TY = TextBottom - RowCount[i] * RowH;
		const float TX = CX - (WhoW + RowsW) * 0.5f;
		if (bWho)
		{
			const FLinearColor WhoC = S->bSpeakerColours ? FDragonUIStyle::SpeakerColor(L.ColourIdx) : FDragonUIStyle::Color(EDragonColor::Mist);
			P.Txt(Who[i], TX, TY, EDragonType::Subtitle, FDragonUIStyle::WithAlpha(WhoC, LA), 0.f, EDragonTextFx::Outline, Px);
		}
		float RX = TX + WhoW;
		const float TagY = TY + Px * 0.12f;
		if (L.bDistant)
		{
			P.Txt(DistantStr, RX, TagY, EDragonType::ProseItalic, FDragonUIStyle::WithAlpha(Faint, LA), 0.f, EDragonTextFx::Outline, Px * 0.8f);
			RX += (float)P.Measure(DistantStr, EDragonType::ProseItalic, Px * 0.8f).X;
		}
		if (bTag)
		{
			P.Txt(TagStr[i], RX, TagY, EDragonType::ProseItalic, FDragonUIStyle::WithAlpha(Faint, LA), 0.f, EDragonTextFx::Outline, Px * 0.8f);
			RX += (float)P.Measure(TagStr[i], EDragonType::ProseItalic, Px * 0.8f).X;
		}
		for (int32 r = 0; r < RowCount[i]; ++r)
			P.Txt(Rows[i][r], r == 0 ? RX : TX + WhoW, TY + r * RowH, EDragonType::Subtitle, FDragonUIStyle::WithAlpha(Frost, LA), 0.f, EDragonTextFx::Outline, Px);

		// The speaker is off-screen: a chevron at that edge of the block.
		const int8 Side = Sv.OffscreenSide.IsValidIndex(i) ? Sv.OffscreenSide[i] : 0;
		if (Side != 0 && S->bSubtitleDirection)
		{
			const float ChX = Side < 0 ? CX - BlockW * 0.5f - 14.f : CX + BlockW * 0.5f + 14.f;
			SideChevron(P, ChX, (TY + TextBottom) * 0.5f, Side, FDragonUIStyle::Color(EDragonColor::Frost, 0.85f * LA));
		}
		TextBottom = TY - LineGap;
	}
	Y -= BlockH + 8.f;

	// A prompt owns the centre while it shows: the card waits (five stacked elements over the dragon
	// were clutter: round 2, item 20). The line itself still names the speaker.
	const FUiPromptView& Pv = F.Prompts;
	const bool bPromptUp = Pv.bHasPrimary && !Pv.Primary.Text.IsEmpty() && Ctx.Alpha(EHudElement::Prompts) > 0.05f;

	// The speaker card, the first time a named character speaks in a scene: above the block,
	// left-aligned to a 420-wide column (SYS_UI §5.12). Not in the letterbox: the line already names
	// the speaker, and a card floating over the picture repeated it (round 1, item 17).
	if (Sv.bHasCard && !Sv.Card.Name.IsEmpty() && !bInBar && !bPromptUp)
	{
		const FDragonSpeakerCard& C = Sv.Card;
		const float CA = FMath::Clamp(FMath::Min(C.Age / 0.3f, (C.Duration - C.Age) / 0.4f), 0.f, 1.f);
		if (CA > 0.003f)
		{
			P.PushAlpha(CA);
			const float X = CX - 210.f, CY = Y - 72.f;
			const int32 Sigil = (int32)(GetTypeHash(C.SpeakerId) % 6u);
			static const FName Sigils[6] = { TEXT("sigil.0"), TEXT("sigil.1"), TEXT("sigil.2"), TEXT("sigil.3"), TEXT("sigil.4"), TEXT("sigil.5") };
			P.Icon(Sigils[Sigil], X + 20.f, CY + 36.f, 40.f, FDragonUIStyle::Color(EDragonColor::Bronze));
			const FVector2D NameSz = P.Txt(C.Name.ToString(), X + 52.f, CY + 8.f, EDragonType::H3, Frost, 0.f, EDragonTextFx::Outline, 22.f);
			const float RuleY = CY + 8.f + (float)NameSz.Y + 3.f;
			P.Line(X + 52.f, RuleY + 1.f, X + 172.f, RuleY + 1.f, FDragonUIStyle::Color(EDragonColor::Shadow, 0.7f), 1.f);
			P.RectH(X + 52.f, RuleY, 120.f, 1.f, FDragonUIStyle::Color(EDragonColor::BronzeDim), FDragonUIStyle::Color(EDragonColor::BronzeDim, 0.f));
			if (!C.Role.IsEmpty())
				P.Txt(C.Role.ToString(), X + 52.f, RuleY + 5.f, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Mist), 0.f, EDragonTextFx::Outline);
			P.PopAlpha();
		}
	}
	P.PopAlpha();
}
