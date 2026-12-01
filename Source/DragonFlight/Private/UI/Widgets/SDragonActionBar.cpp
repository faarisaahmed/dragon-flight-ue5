#include "UI/Widgets/SDragonActionBar.h"
#include "DragonFlight.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "Input/Events.h"
#include "Input/Reply.h"

namespace
{
	constexpr float BarH = 56.f;
	constexpr float GlyphPx = 30.f;    // 26 read as tiny next to 15 px labels (round 1, item 14)
	constexpr float GlyphGap = 8.f;
	constexpr float ItemGap = 28.f;
	constexpr float PairGap = 4.f;     // an unlabelled glyph pairs with the next one ("[Z] [C] Category")

	float ItemWidth(const FDragonActionBarItem& It, EUiInputDevice Device)
	{
		const FKey Key = FDragonActions::Get().PrimaryKey((EDragonAction)It.Action, Device);
		const float GW = (float)FDragonPainter::GlyphSize(Key, GlyphPx).X;
		// No label, no label gap: the glyph alone (the old layout left it orphaned before its pair).
		if (It.Label.IsEmpty()) return GW;
		return GW + GlyphGap + (float)DragonWidgets::Measure(It.Label.ToString(), EDragonType::Small).X;
	}

	float GapAfter(const FDragonActionBarItem& It) { return It.Label.IsEmpty() ? PairGap : ItemGap; }
}

void SDragonActionBar::Construct(const FArguments& InArgs)
{
	Items = InArgs._Items;
	bRule = InArgs._bRule;
	LeftNote = InArgs._LeftNote;
	OnAction = InArgs._OnAction;
}

FVector2D SDragonActionBar::ComputeDesiredSize(float LayoutScaleMultiplier) const
{
	const EUiInputDevice Device = DragonWidgets::GlyphDevice();
	const TArray<FDragonActionBarItem> List = Items.Get();
	float Wd = 0.f;
	for (const FDragonActionBarItem& It : List) Wd += ItemWidth(It, Device) + GapAfter(It);
	const float Note = (float)DragonWidgets::Measure(LeftNote.Get().ToString(), EDragonType::Small).X;
	if (Note > 0.f) Wd += Note + ItemGap;
	return FVector2D(Wd, BarH);
}

int32 SDragonActionBar::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W();
	const float CY = 8.f + (BarH - 8.f) * 0.5f;
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Faint = FDragonUIStyle::Color(EDragonColor::Faint);

	// The hairline that closes a Hall screen, fading out at both ends rather than stopping dead. Not
	// over the live flyover (front-end screens pass bRule false): there it cut across the scene
	// (round 1, item 13).
	if (bRule)
	{
		const float Fade = FMath::Min(160.f, W * 0.15f);
		const FLinearColor Edge = FDragonUIStyle::Color(EDragonColor::BronzeDim, 0.8f);
		P.RectH(0.f, 0.f, Fade, 1.f, FDragonUIStyle::WithAlpha(Edge, 0.f), Edge);
		P.Rect(Fade, 0.f, W - Fade * 2.f, 1.f, Edge);
		P.RectH(W - Fade, 0.f, Fade, 1.f, Edge, FDragonUIStyle::WithAlpha(Edge, 0.f));
	}

	const FString Note = LeftNote.Get().ToString();
	if (!Note.IsEmpty())
	{
		const FVector2D NS = P.Measure(Note, EDragonType::Small);
		P.Txt(Note, 0.f, CY - (float)NS.Y * 0.5f, EDragonType::Small, Faint, 0.f, EDragonTextFx::None);
	}

	// Right-aligned, in the order given: the first item ends up leftmost, like reading order.
	const EUiInputDevice Device = DragonWidgets::GlyphDevice();
	const TArray<FDragonActionBarItem> List = Items.Get();
	ItemRects.SetNum(List.Num());
	float Total = 0.f;
	for (int32 i = 0; i < List.Num(); ++i) Total += ItemWidth(List[i], Device) + (i + 1 < List.Num() ? GapAfter(List[i]) : 0.f);
	float X = W - Total;
	for (int32 i = 0; i < List.Num(); ++i)
	{
		const FDragonActionBarItem& It = List[i];
		const float IW = ItemWidth(It, Device);
		ItemRects[i] = FSlateRect(X, 8.f, X + IW, BarH);
		const FLinearColor C = !It.bEnabled ? Faint : (i == Hovered ? Frost : Mist);
		const FKey Key = FDragonActions::Get().PrimaryKey((EDragonAction)It.Action, Device);
		const FVector2D GS = P.GlyphKey(Key, X, CY - GlyphPx * 0.5f, GlyphPx, C);
		if (It.bHold) P.HoldMark(X, CY - GlyphPx * 0.5f, (float)GS.X, (float)GS.Y, C, -1.f);   // an underline track, not a ring
		if (!It.Label.IsEmpty())
		{
			const float LX = X + (float)GS.X + GlyphGap;
			const FVector2D LS = P.Measure(It.Label.ToString(), EDragonType::Small);
			P.Txt(It.Label.ToString(), LX, CY - (float)LS.Y * 0.5f, EDragonType::Small, C, 0.f, EDragonTextFx::None);
		}
		X += IW + GapAfter(It);
	}
	return P.EndLayer();
}

FReply SDragonActionBar::OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
	const FVector2D L = MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition());
	const TArray<FDragonActionBarItem> List = Items.Get();
	for (int32 i = 0; i < ItemRects.Num() && i < List.Num(); ++i)
	{
		if (!ItemRects[i].ExtendBy(FMargin(6.f, 0.f)).ContainsPoint(FVector2f((float)L.X, (float)L.Y))) continue;
		if (!List[i].bEnabled)
		{
			DragonWidgets::Sound(EUiSfx::Deny);
			return FReply::Handled();
		}
		// The screen runs the same path as the key (and plays its own sound there).
		OnAction.ExecuteIfBound((EDragonAction)List[i].Action);
		return FReply::Handled();
	}
	return FReply::Unhandled();
}

FReply SDragonActionBar::OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	const FVector2D L = MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition());
	int32 Hit = -1;
	for (int32 i = 0; i < ItemRects.Num(); ++i)
	{
		if (ItemRects[i].ExtendBy(FMargin(6.f, 0.f)).ContainsPoint(FVector2f((float)L.X, (float)L.Y))) { Hit = i; break; }
	}
	if (Hit != Hovered)
	{
		Hovered = Hit;
		Invalidate(EInvalidateWidgetReason::Paint);
	}
	return FReply::Unhandled();
}

void SDragonActionBar::OnMouseLeave(const FPointerEvent& MouseEvent)
{
	SLeafWidget::OnMouseLeave(MouseEvent);
	if (Hovered != -1)
	{
		Hovered = -1;
		Invalidate(EInvalidateWidgetReason::Paint);
	}
}
