#include "UI/Hud/DragonHudModules.h"

#include "DragonIds.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUISound.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

namespace
{
	float BannerHoldS() { static FDragonTuned V(TEXT("Banner.HoldS"), 3.2f); return V.Get(); }
	float ChapterS() { static FDragonTuned V(TEXT("Banner.ChapterS"), 4.2f); return V.Get(); }
	float RepeatS() { static FDragonTuned V(TEXT("Banner.RepeatS"), 2.5f); return V.Get(); }

	/** 0..1..0 over a card's life: InS in (ease out), hold, OutS out (ease in). */
	float CardAlpha(double T, float InS, float Total, float OutS)
	{
		if (T < 0.0 || T > Total) return 0.f;
		if (T < InS) return DragonEase::Out((float)(T / FMath::Max(InS, 1e-3f)));
		if (T > Total - OutS) return 1.f - DragonEase::InQuad((float)((T - (Total - OutS)) / FMath::Max(OutS, 1e-3f)));
		return 1.f;
	}
}

void FHudBanners::Tick(const FHudCtx& Ctx)
{
	const FUiHudFrame& F = Ctx.F();
	const double Now = Ctx.Now;
	const float In = FDragonUIStyle::Motion(EDragonMotion::BannerIn);
	const float Out = FDragonUIStyle::Motion(EDragonMotion::BannerOut);

	// The chapter card: a new chapter eyebrow on the objective ("Chapter III · Straight Lines").
	const FText& Chapter = F.Objective.Objective.Chapter;
	if (!Chapter.IsEmpty() && !Chapter.EqualTo(LastChapter))
	{
		LastChapter = Chapter;
		ChapterAt = Now;
		FString L, R;
		if (Chapter.ToString().Split(TEXT(" \u00B7 "), &L, &R))
		{
			ChapterEyebrow = L.ToUpper();
			ChapterTitle = R;
		}
		else
		{
			ChapterEyebrow.Reset();
			ChapterTitle = Chapter.ToString();
		}
	}

	if (F.Region.ArrivalSerial != LastArrival)
	{
		LastArrival = F.Region.ArrivalSerial;
		// Hunted (or bound): no "DISCOVERED" card over an encounter; the place is still known, the
		// banner is just not the thing to read with a net in the air (playtest round 1).
		const bool bHuntBusy = F.Hunt.bHunted || F.Hunt.bBound || F.Hunt.bCaptive;
		if (F.Region.ArrivalSerial != 0 && F.Region.bOver && !F.Region.Name.IsEmpty() && !bHuntBusy)
		{
			Arrival = F.Region;
			bFirstVisit = F.Region.bArrivalFirstVisit;
			// SYS_UI §5.11: first visit 600 in / 3.2 hold / 1200 out; a return is smaller and 2.5 s.
			ArrivalTotalS = bFirstVisit ? In + BannerHoldS() + Out : FMath::Max(RepeatS(), In + 0.1f);
			// Never over the chapter card: the arrival waits for it.
			const double ChapterEnd = ChapterAt >= 0.0 ? ChapterAt + ChapterS() : -1.0;
			ArrivalAt = FMath::Max(Now, ChapterEnd);
			if (DiscoveredStr.IsEmpty())
			{
				static const FName Key(TEXT("ui.hud.banner.discovered"));
				DiscoveredStr = FDragonStrings::Find(Key) ? FDragonStrings::Get(Key).ToString() : FString(TEXT("Discovered"));
			}
			if (bFirstVisit && Ctx.WorldContext) DragonUISfx::Play(Ctx.WorldContext, EUiSfx::Discovery);
		}
	}
}

bool FHudBanners::IsAnimating() const
{
	// A banner mid-hold is fine for a shot; its entrance or exit is not.
	const double Now = DragonUINow();
	const float In = FDragonUIStyle::Motion(EDragonMotion::BannerIn);
	const float Out = FDragonUIStyle::Motion(EDragonMotion::BannerOut);
	if (ArrivalAt >= 0.0)
	{
		const double T = Now - ArrivalAt;
		if ((T >= -0.01 && T < In) || (T > ArrivalTotalS - Out && T < ArrivalTotalS)) return true;
	}
	if (ChapterAt >= 0.0)
	{
		const double T = Now - ChapterAt;
		if ((T >= 0.0 && T < 2.0) || (T > ChapterS() - 0.8 && T < ChapterS())) return true;
	}
	return false;
}

float FHudBanners::ArrivalAlpha(double Now) const
{
	if (ArrivalAt < 0.0) return 0.f;
	return CardAlpha(Now - ArrivalAt, FDragonUIStyle::Motion(EDragonMotion::BannerIn), ArrivalTotalS, FDragonUIStyle::Motion(EDragonMotion::BannerOut));
}

void FHudBanners::PaintArrival(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned BannerY(TEXT("Banner.Y"), 0.20f);
	static FDragonTuned BannerPx(TEXT("Banner.Px"), 54.f);
	static FDragonTuned RuleW(TEXT("Banner.RuleW"), 520.f);

	// A banner already up when the lag sees him gives way at once.
	const FUiHuntView& Hv = Ctx.F().Hunt;
	if (Hv.bHunted || Hv.bBound || Hv.bCaptive) return;
	const double T = Ctx.Now - ArrivalAt;
	const float In = FDragonUIStyle::Motion(EDragonMotion::BannerIn);
	const float Out = FDragonUIStyle::Motion(EDragonMotion::BannerOut);
	const float A = CardAlpha(T, In, ArrivalTotalS, Out);
	if (A <= 0.003f) return;
	P.PushAlpha(A);

	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const float CX = Ctx.CentreX();
	const float Y = (float)Ctx.Size.Y * BannerY.Get();
	const float Px = bFirstVisit ? BannerPx.Get() : BannerPx.Get() * 0.74f;   // 54 -> 40 on a return
	const float Rise = bReduced ? 0.f : 6.f * (1.f - DragonEase::Out((float)(T / FMath::Max(In, 1e-3f))));

	// "DISCOVERED" over the name on a first visit: Frost words (Woad type was 2.4:1 on bright sky:
	// round 2, item 3) between two Woad diamonds, which keep the discovery colour.
	if (bFirstVisit && !DiscoveredStr.IsEmpty())
	{
		const FVector2D DS = P.Txt(DiscoveredStr, CX, Y - 28.f + Rise, EDragonType::Eyebrow, FDragonUIStyle::Color(EDragonColor::Frost), 0.5f, EDragonTextFx::Outline);
		const float DY = Y - 28.f + Rise + (float)DS.Y * 0.5f;
		const FLinearColor Woad = FDragonUIStyle::Color(EDragonColor::Woad);
		P.Diamond(CX - (float)DS.X * 0.5f - 14.f, DY, 3.5f, FLinearColor(0.f, 0.f, 0.f, 0.5f), true);
		P.Diamond(CX + (float)DS.X * 0.5f + 14.f, DY, 3.5f, FLinearColor(0.f, 0.f, 0.f, 0.5f), true);
		P.Diamond(CX - (float)DS.X * 0.5f - 14.f, DY, 2.6f, Woad, true);
		P.Diamond(CX + (float)DS.X * 0.5f + 14.f, DY, 2.6f, Woad, true);
	}

	// (M3 round 2) a soft dark scrim behind the name and its epithet: white italic over bright sky or
	// sunlit turf was unreadable (radial, ~35 %, no edge)
	{
		const float NameW = (float)P.Measure(Arrival.Name.ToString(), EDragonType::Banner, Px).X;
		const float SR = FMath::Max(NameW * 0.5f + 90.f, RuleW.Get() * (bFirstVisit ? 0.5f : 0.35f) + 40.f);
		P.SoftEllipse(CX, Y + Px * (bFirstVisit ? 0.95f : 0.6f), SR, Px * (bFirstVisit ? 1.7f : 1.2f), FDragonUIStyle::Color(EDragonColor::Shadow, 0.35f));
	}
	const FVector2D NameSz = P.Txt(Arrival.Name.ToString(), CX, Y + Rise, EDragonType::Banner, FDragonUIStyle::Color(EDragonColor::Frost), 0.5f, EDragonTextFx::Outline, Px);

	// The knotted rule inks outward from its knot under the name (the knot leads by 60 ms).
	const float Ink = FDragonUIStyle::Motion(EDragonMotion::InkDraw);
	const float Draw = bReduced ? 1.f : DragonEase::Out((float)((T - 0.15) / FMath::Max(Ink, 1e-3f)));
	const float RW = RuleW.Get() * (bFirstVisit ? 1.f : 0.7f);
	const float RuleTop = Y + FMath::Max((float)NameSz.Y, Px) + 2.f;
	P.RuleInk(CX, RuleTop, RW, FMath::Max(Draw, 0.f), FDragonUIStyle::Color(EDragonColor::Bronze, 0.9f));

	if (bFirstVisit && !Arrival.Gloss.IsEmpty())
	{
		const float GlossA = bReduced ? 1.f : DragonEase::Out((float)((T - 0.3) / FMath::Max(In, 1e-3f)));
		P.Txt(Arrival.Gloss.ToString(), CX, RuleTop + RW / 16.f + 4.f, EDragonType::ProseItalic, FDragonUIStyle::Color(EDragonColor::Frost, 0.95f * GlossA), 0.5f, EDragonTextFx::Outline, 24.f);   // >= 22 px italic (round 2, item 3)
	}
	P.PopAlpha();
}

void FHudBanners::PaintChapter(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned BannerPx(TEXT("Banner.Px"), 54.f);
	static FDragonTuned RuleW(TEXT("Banner.RuleW"), 520.f);
	static FDragonTuned LetterboxH(TEXT("Letterbox.H"), 0.11f);

	const double T = Ctx.Now - ChapterAt;
	const float Total = ChapterS();
	if (T < 0.0 || T > Total || ChapterTitle.IsEmpty()) return;
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const float W = (float)Ctx.Size.X, H = (float)Ctx.Size.Y;

	// The letterbox bars come in first (the scene's own bars when a scene plays: not twice).
	if (!Ctx.F().Cinema.bScene)
	{
		const float Bar01 = CardAlpha(T, 0.6f, Total, 0.6f);
		const float BarH = LetterboxH.Get() * H;
		if (bReduced) { P.Rect(0.f, 0.f, W, BarH, FLinearColor(0.f, 0.f, 0.f, Bar01)); P.Rect(0.f, H - BarH, W, BarH, FLinearColor(0.f, 0.f, 0.f, Bar01)); }
		else if (Bar01 > 0.003f) { P.Rect(0.f, 0.f, W, BarH * Bar01, FLinearColor::Black); P.Rect(0.f, H - BarH * Bar01, W, BarH * Bar01, FLinearColor::Black); }
	}

	const float A = CardAlpha(T - 0.3, 0.6f, Total - 0.3f, 0.8f);
	if (A <= 0.003f) return;
	P.NextLayer();
	P.PushAlpha(A);
	const float CX = Ctx.CentreX();
	const float Y = H * 0.40f;

	// "CHAPTER III": its letter-spacing collapses from 600 to 240 over 1.6 s.
	if (!ChapterEyebrow.IsEmpty())
	{
		const float K = bReduced ? 1.f : DragonEase::Out((float)((T - 0.3) / 1.6));
		const int32 Tracking = FMath::RoundToInt(FMath::Lerp(600.f, 240.f, K));
		const FSlateFontInfo Font = FDragonUIStyle::FaceFont(EDragonFace::BarlowCondSemiBold, 14.f * FDragonUIStyle::TextScale(), Tracking);
		P.TxtFont(ChapterEyebrow, CX, Y, Font, FDragonUIStyle::Color(EDragonColor::Bronze), 0.5f, EDragonTextFx::Outline);
	}

	// The title fades up through a fake blur: three offset copies converging onto the real one.
	const float TitleY = Y + 30.f;
	const float K = DragonEase::Out((float)((T - 0.6) / 1.2));
	const FString& Title = ChapterTitle;
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	if (!bReduced && K < 0.999f)
	{
		const float D = 6.f * (1.f - K);
		const FLinearColor Ghost = FDragonUIStyle::WithAlpha(Frost, 0.2f * FMath::Clamp(K * 3.f, 0.f, 1.f));
		P.Txt(Title, CX - D, TitleY, EDragonType::Banner, Ghost, 0.5f, EDragonTextFx::None, BannerPx.Get());
		P.Txt(Title, CX + D, TitleY, EDragonType::Banner, Ghost, 0.5f, EDragonTextFx::None, BannerPx.Get());
		P.Txt(Title, CX, TitleY + D, EDragonType::Banner, Ghost, 0.5f, EDragonTextFx::None, BannerPx.Get());
	}
	const FVector2D Sz = P.Txt(Title, CX, TitleY, EDragonType::Banner, FDragonUIStyle::WithAlpha(Frost, K), 0.5f, EDragonTextFx::Outline, BannerPx.Get());

	const float Ink = FDragonUIStyle::Motion(EDragonMotion::InkDraw);
	const float Draw = bReduced ? 1.f : DragonEase::Out((float)((T - 1.2) / FMath::Max(Ink * 1.5f, 1e-3f)));
	if (Draw > 0.f) P.RuleInk(CX, TitleY + FMath::Max((float)Sz.Y, BannerPx.Get()) + 4.f, RuleW.Get(), Draw, FDragonUIStyle::Color(EDragonColor::Bronze, 0.9f));
	P.PopAlpha();
}

void FHudBanners::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	// Cards are not presence elements (they announce, then go), so they ignore the context fade.
	// A cutscene hides them with the rest of the HUD (the layer); the Off mode and F6 do here.
	const bool bOff = Ctx.Settings && (!Ctx.Settings->bShowHud || Ctx.Settings->HudMode == EDragonHudMode::Off);
	if (bOff) return;
	if (ChapterAt >= 0.0) PaintChapter(P, Ctx);
	if (ArrivalAt >= 0.0) PaintArrival(P, Ctx);
}
