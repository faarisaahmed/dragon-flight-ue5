#include "UI/Widgets/SDragonTabBar.h"
#include "DragonFlight.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Input/Events.h"
#include "Input/Reply.h"

namespace
{
	struct FTabMetrics
	{
		EDragonType Type;
		float Gap;          // between tab names (SYS_UI §4: 44)
		float GlyphPx;
		float GlyphGap;     // between the LB/RB glyph and the nearest tab
		float TabY;
		float RuleGap;      // text bottom to the hairline
		float KnotPx;
		float Height;
	};

	const FTabMetrics& Metrics(bool bSmall)
	{
		static const FTabMetrics Big = { EDragonType::H3, 44.f, 28.f, 28.f, 8.f, 12.f, 18.f, 60.f };   // 28 px caps: at 24 the [Q] read as "0" (round 1, item 14)
		static const FTabMetrics Small = { EDragonType::Eyebrow, 32.f, 20.f, 20.f, 6.f, 10.f, 13.f, 44.f };
		return bSmall ? Small : Big;
	}

	bool IsTabVisible(const TArray<bool>& Vis, int32 i)
	{
		return Vis.Num() == 0 || (Vis.IsValidIndex(i) && Vis[i]);
	}

	EDragonAction PrevAction(bool bSmall) { return bSmall ? EDragonAction::MenuSubPrev : EDragonAction::MenuTabPrev; }
	EDragonAction NextAction(bool bSmall) { return bSmall ? EDragonAction::MenuSubNext : EDragonAction::MenuTabNext; }
}

void SDragonTabBar::Construct(const FArguments& InArgs)
{
	Tabs = InArgs._Tabs;
	Active = InArgs._Active;
	Visible = InArgs._Visible;
	NewDot = InArgs._NewDot;
	Trailing = InArgs._Trailing;
	bSmall = InArgs._bSmall;
	bShowGlyphs = InArgs._bShowGlyphs;
	OnTabClicked = InArgs._OnTabClicked;
	KnotT.Snap(1.f);
}

int32 SDragonTabBar::NextVisible(int32 Dir) const
{
	const int32 N = Tabs.Num();
	if (N == 0) return -1;
	const TArray<bool> Vis = Visible.Get();
	const int32 Cur = FMath::Clamp(Active.Get(), 0, N - 1);
	const int32 Step = Dir < 0 ? -1 : 1;
	for (int32 k = 1; k < N; ++k)
	{
		const int32 i = ((Cur + Step * k) % N + N) % N;
		if (IsTabVisible(Vis, i)) return i;
	}
	return -1;
}

void SDragonTabBar::Layout(const FGeometry& G, TArray<FSlateRect>& OutRects) const
{
	const FTabMetrics& M = Metrics(bSmall);
	const float W = (float)G.GetLocalSize().X;
	const TArray<bool> Vis = Visible.Get();
	const int32 N = Tabs.Num();
	OutRects.SetNum(N + 2);

	TArray<float, TInlineAllocator<12>> Widths;
	Widths.SetNum(N);
	float Group = 0.f;
	int32 Shown = 0;
	float TextH = 0.f;
	for (int32 i = 0; i < N; ++i)
	{
		if (!IsTabVisible(Vis, i)) { Widths[i] = 0.f; continue; }
		const FVector2D S = DragonWidgets::Measure(Tabs[i].ToString(), M.Type);
		Widths[i] = (float)S.X;
		TextH = FMath::Max(TextH, (float)S.Y);
		Group += (float)S.X;
		++Shown;
	}
	Group += FMath::Max(0, Shown - 1) * M.Gap;

	const float GlyphW = bShowGlyphs ? (float)FDragonPainter::GlyphSize(FDragonActions::Get().PrimaryKey(PrevAction(bSmall), DragonWidgets::GlyphDevice()), M.GlyphPx).X : 0.f;
	const float GlyphSpace = bShowGlyphs ? GlyphW + M.GlyphGap : 0.f;
	const float TrailW = (float)DragonWidgets::Measure(Trailing.Get().ToString(), EDragonType::Small).X;

	// Centred, unless that would run into the trailing header: then it slides left just enough.
	float X = (W - Group) * 0.5f;
	const float RightLimit = W - (TrailW > 0.f ? TrailW + 32.f : 0.f) - GlyphSpace;
	if (X + Group > RightLimit) X = FMath::Max(GlyphSpace, RightLimit - Group);

	const float First = X;
	for (int32 i = 0; i < N; ++i)
	{
		if (!IsTabVisible(Vis, i)) { OutRects[i] = FSlateRect(0.f, 0.f, 0.f, 0.f); continue; }
		// The hit area spans half the gap either side, so clicks between names still land.
		OutRects[i] = FSlateRect(X, M.TabY, X + Widths[i], M.TabY + TextH);
		X += Widths[i] + M.Gap;
	}
	const float Last = X - M.Gap;
	OutRects[N] = bShowGlyphs ? FSlateRect(First - M.GlyphGap - GlyphW, M.TabY, First - M.GlyphGap, M.TabY + M.GlyphPx) : FSlateRect(0.f, 0.f, 0.f, 0.f);
	OutRects[N + 1] = bShowGlyphs ? FSlateRect(Last + M.GlyphGap, M.TabY, Last + M.GlyphGap + GlyphW, M.TabY + M.GlyphPx) : FSlateRect(0.f, 0.f, 0.f, 0.f);
}

FVector2D SDragonTabBar::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	const FTabMetrics& M = Metrics(bSmall);
	const TArray<bool> Vis = Visible.Get();
	float Wd = 0.f;
	int32 Shown = 0;
	for (int32 i = 0; i < Tabs.Num(); ++i)
	{
		if (!IsTabVisible(Vis, i)) continue;
		Wd += (float)DragonWidgets::Measure(Tabs[i].ToString(), M.Type).X;
		++Shown;
	}
	Wd += FMath::Max(0, Shown - 1) * M.Gap;
	if (bShowGlyphs) Wd += 2.f * (M.GlyphPx * 1.5f + M.GlyphGap);
	const float TrailW = (float)DragonWidgets::Measure(Trailing.Get().ToString(), EDragonType::Small).X;
	if (TrailW > 0.f) Wd += TrailW + 32.f;
	return FVector2D(Wd, M.Height);
}

int32 SDragonTabBar::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const FTabMetrics& M = Metrics(bSmall);
	Layout(AllottedGeometry, CachedRects);
	const int32 N = Tabs.Num();
	if (N == 0) return LayerId;
	const float W = P.W();
	const int32 Act = FMath::Clamp(Active.Get(), 0, N - 1);
	const TArray<bool> Dots = NewDot.Get();
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);

	float TextBottom = M.TabY;
	for (int32 i = 0; i < N; ++i) if (CachedRects[i].GetArea() > 0.f) TextBottom = FMath::Max(TextBottom, CachedRects[i].Bottom);
	const float RuleY = TextBottom + M.RuleGap;

	// The full-width hairline the knot rides on.
	P.Line(0.f, RuleY, W, RuleY, FDragonUIStyle::Color(bSmall ? EDragonColor::Hairline : EDragonColor::BronzeDim));

	// The knot and its bronze inlay slide to the active tab (Panel, 280 ms) and turn 60°.
	const FSlateRect& AR = CachedRects[Act];
	const float ToX = (AR.Left + AR.Right) * 0.5f;
	const float ToW = AR.Right - AR.Left;
	const float T = KnotT.Value();
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	auto DrawKnot = [&](float KX, float KW, float A, float Turn)
	{
		if (A <= 0.f) return;
		P.Line(KX - KW * 0.5f, RuleY, KX + KW * 0.5f, RuleY, FDragonUIStyle::WithAlpha(Bronze, 0.85f * A));
		P.Knot(KX, RuleY, M.KnotPx, FDragonUIStyle::WithAlpha(Bronze, A), Turn);
	};
	if (bReduced || T >= 1.f || LastActive < 0)
	{
		// Reduce Motion: no slide, no turn: the old position fades out while the new fades in.
		if (bReduced && T < 1.f) DrawKnot(KnotFromX, KnotFromW, 1.f - T, TurnCount * 60.f);
		DrawKnot(ToX, ToW, bReduced ? T : 1.f, TurnCount * 60.f);
	}
	else
	{
		DrawKnot(FMath::Lerp(KnotFromX, ToX, T), FMath::Lerp(KnotFromW, ToW, T), 1.f, (TurnCount - 1 + T) * 60.f);
	}

	P.NextLayer();
	for (int32 i = 0; i < N; ++i)
	{
		const FSlateRect& R = CachedRects[i];
		if (R.GetArea() <= 0.f) continue;
		const FLinearColor C = i == Act ? Frost : (i == Hovered ? FMath::Lerp(Mist, Frost, 0.8f) : Mist);
		P.Txt(Tabs[i].ToString(), R.Left, R.Top, M.Type, C, 0.f, EDragonTextFx::Shadow);
		// New content: a small Woad diamond after the name until the tab is opened.
		if (Dots.IsValidIndex(i) && Dots[i]) P.Diamond(R.Right + 9.f, (R.Top + R.Bottom) * 0.5f, 3.f, FDragonUIStyle::Color(EDragonColor::Woad), true);
	}

	if (bShowGlyphs)
	{
		const FSlateRect& GP = CachedRects[N];
		const FSlateRect& GN = CachedRects[N + 1];
		const float GY = (TextBottom + M.TabY) * 0.5f - M.GlyphPx * 0.5f;
		P.Glyph(PrevAction(bSmall), GP.Left, GY, M.GlyphPx, Hovered == N ? Frost : Mist);
		P.Glyph(NextAction(bSmall), GN.Left, GY, M.GlyphPx, Hovered == N + 1 ? Frost : Mist);
	}

	const FString Trail = Trailing.Get().ToString();
	if (!Trail.IsEmpty())
	{
		const FVector2D TS = P.Measure(Trail, EDragonType::Small);
		P.Txt(Trail, W, (TextBottom + M.TabY) * 0.5f - (float)TS.Y * 0.5f, EDragonType::Small, Mist, 1.f, EDragonTextFx::Shadow);
	}
	return P.EndLayer();
}

FReply SDragonTabBar::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	const FVector2D L = MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition());
	const int32 N = Tabs.Num();
	for (int32 i = 0; i < CachedRects.Num(); ++i)
	{
		const FSlateRect R = CachedRects[i].ExtendBy(FMargin(10.f, 8.f));
		if (CachedRects[i].GetArea() <= 0.f || !R.ContainsPoint(FVector2f((float)L.X, (float)L.Y))) continue;
		// The owner switches pages (and plays the Tab sound) through OnTabClicked, as for Q/E.
		const int32 Target = i < N ? i : NextVisible(i == N ? -1 : 1);
		if (Target >= 0 && Target != Active.Get()) OnTabClicked.ExecuteIfBound(Target);
		return FReply::Handled();
	}
	return FReply::Unhandled();
}

FReply SDragonTabBar::OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	const FVector2D L = MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition());
	int32 Hit = -1;
	for (int32 i = 0; i < CachedRects.Num(); ++i)
	{
		if (CachedRects[i].GetArea() > 0.f && CachedRects[i].ExtendBy(FMargin(10.f, 8.f)).ContainsPoint(FVector2f((float)L.X, (float)L.Y))) { Hit = i; break; }
	}
	if (Hit != Hovered)
	{
		Hovered = Hit;
		Invalidate(EInvalidateWidgetReason::Paint);
	}
	return FReply::Unhandled();
}

void SDragonTabBar::OnMouseLeave(const FPointerEvent& MouseEvent)
{
	SLeafWidget::OnMouseLeave(MouseEvent);
	if (Hovered != -1)
	{
		Hovered = -1;
		Invalidate(EInvalidateWidgetReason::Paint);
	}
}

void SDragonTabBar::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SLeafWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	const int32 Act = Active.Get();
	if (Act == LastActive) return;
	if (LastActive < 0 || !CachedRects.IsValidIndex(LastActive) || !CachedRects.IsValidIndex(Act))
	{
		// First sight (or no layout yet): the knot is simply there.
		LastActive = Act;
		KnotT.Snap(1.f);
		return;
	}
	// Start from wherever the knot is now, so a quick double switch never jumps.
	const FSlateRect& Old = CachedRects[LastActive];
	const float T = KnotT.Value();
	KnotFromX = FMath::Lerp(KnotFromX, (Old.Left + Old.Right) * 0.5f, T >= 1.f ? 1.f : T);
	KnotFromW = FMath::Lerp(KnotFromW, Old.Right - Old.Left, T >= 1.f ? 1.f : T);
	LastActive = Act;
	++TurnCount;
	KnotT.Snap(0.f);
	KnotT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Panel));
}
