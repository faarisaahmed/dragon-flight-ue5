#include "UI/Chart/SDragonChart.h"

#include "DragonAtlasSubsystem.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "InputCoreTypes.h"
#include "Rendering/DrawElements.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIAssets.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"
#include "UI/Widgets/DragonWidgetCommon.h"

// Mór's Chart: layout and paint composition (IMPL_M3 §4.2; SYS_UI §8.5). The square sheet on the
// left (FDragonChartPainter::PaintSheet), the side panel on the right (the hovered thing's card over
// the legend), the title above the sheet, the readout and the scale bar under it, the rose, the pad
// cursor and the pin picker. Everything is LOCAL units of the widget (1080 on the short side).

namespace
{
	constexpr int32 GLegendRows = 1 + (int32)EDragonChartLayer::Count;
	// The baked rose on Map_Ink_4096 (ChartIcons.json "inkSheet.rose"): the live one stands in when it is off-screen.
	const FVector2D GBakedRoseUV(0.92371, 0.83972);
	constexpr float GPickerShapeR = 72.f;
	constexpr float GPickerInkR = 60.f;
	constexpr float GPickerSlotR = 22.f;
	constexpr float GPickerHubR = 28.f;

	double RectSide(const FSlateRect& R) { return (double)R.Right - (double)R.Left; }
	FVector2D RectCentre(const FSlateRect& R) { return FVector2D(((double)R.Left + (double)R.Right) * 0.5, ((double)R.Top + (double)R.Bottom) * 0.5); }
	bool InRect(const FSlateRect& R, const FVector2D& P) { return P.X >= R.Left && P.X <= R.Right && P.Y >= R.Top && P.Y <= R.Bottom; }

	float PanelWidthFor(const FVector2D& Size)
	{
		static FDragonTuned PanelW(TEXT("Chart.PanelW"), 380.f);
		static FDragonTuned PanelWWide(TEXT("Chart.PanelWWide"), 460.f);
		// 21:9 widens the panel, never the sheet (SYS_UI §8.5): the page is then well over 2100 wide.
		return Size.X >= 2100.0 ? PanelWWide.Get() : PanelW.Get();
	}

	float LegendHeight()
	{
		static FDragonTuned HeadH(TEXT("Chart.LegendHeadH"), 44.f);
		static FDragonTuned RowH(TEXT("Chart.LegendRowH"), 38.f);
		// Header, rows, the charcoal note's line and a foot margin.
		return HeadH.Get() + RowH.Get() * GLegendRows + 30.f + 14.f;
	}

	FSlateRect LegendRowFromPanel(const FSlateRect& Panel, int32 Row)
	{
		static FDragonTuned HeadH(TEXT("Chart.LegendHeadH"), 44.f);
		static FDragonTuned RowH(TEXT("Chart.LegendRowH"), 38.f);
		const float Top = Panel.Bottom - LegendHeight() + HeadH.Get() + RowH.Get() * FMath::Clamp(Row, 0, GLegendRows - 1);
		return FSlateRect(Panel.Left + 14.f, Top, Panel.Right - 14.f, Top + RowH.Get());
	}

	UDragonUIAssets* Assets()
	{
		const UObject* Ctx = (GEngine && GEngine->GameViewport) ? static_cast<const UObject*>(GEngine->GameViewport) : nullptr;
		return UDragonUIAssets::Get(Ctx);
	}

	/** A ChartIcons cell, centred; a small diamond when the atlas is missing. */
	void ChartGlyph(FDragonPainter& P, FName Icon, float CX, float CY, float Px, const FLinearColor& C)
	{
		UDragonUIAssets* A = Assets();
		const FDragonAtlasCell* Cell = A ? A->ChartIconCell(Icon) : nullptr;
		if (Cell && Cell->bValid) P.Cell(EDragonTex::ChartIcons, *Cell, CX - Px * 0.5f, CY - Px * 0.5f, Px, Px, C);
		else P.Diamond(CX, CY, Px * 0.25f, C, true);
	}

	FName PinIcon(int32 Shape)
	{
		static const FName Names[8] = { FName(TEXT("pin.stone")), FName(TEXT("pin.eye")), FName(TEXT("pin.knot")), FName(TEXT("pin.flame")),
			FName(TEXT("pin.tree")), FName(TEXT("pin.wave")), FName(TEXT("pin.question")), FName(TEXT("pin.cross")) };
		return Names[FMath::Clamp(Shape, 0, 7)];
	}

	/** The four inks as pigments on vellum (the picker's swatches sit on vellum discs on either sheet). */
	FLinearColor InkPigment(int32 Ink)
	{
		switch (FMath::Clamp(Ink, 0, 3))
		{
		case 1: return FDragonUIStyle::Color(EDragonColor::WoadInk);
		case 2: return FDragonUIStyle::Color(EDragonColor::MadderInk);
		case 3: return FDragonUITune::Color(TEXT("Color.ChartOchre"), FDragonUIStyle::Token(TEXT("8C6424")));
		default: return FDragonUIStyle::Color(EDragonColor::Ink);
		}
	}

	FName LegendIcon(int32 Row, EDragonChartStyle Style)
	{
		static const FName Names[(int32)EDragonChartLayer::Count] = { FName(TEXT("legend.story")), FName(TEXT("legend.places")), FName(TEXT("legend.hunters")),
			FName(TEXT("legend.trail")), FName(TEXT("legend.pins")), FName(TEXT("legend.grid")) };
		if (Row <= 0) return Style == EDragonChartStyle::Eagle ? FName(TEXT("legend.eagle")) : FName(TEXT("legend.ink"));
		return Names[FMath::Clamp(Row - 1, 0, (int32)EDragonChartLayer::Count - 1)];
	}

	/** Where the picker's hub sits: on the pin's spot, kept clear of the sheet's edges so the ring fits. */
	FVector2D PickerHub(const FDragonChartPainter::FView& V, const FVector2D& AtUV)
	{
		const FSlateRect& S = V.SheetLocal;
		const FVector2D At = V.UVToLocal(AtUV);
		const double M = 112.0;
		return FVector2D(FMath::Clamp(At.X, (double)S.Left + M, FMath::Max((double)S.Right - M, (double)S.Left + M)),
			FMath::Clamp(At.Y, (double)S.Top + M + 20.0, FMath::Max((double)S.Bottom - M - 40.0, (double)S.Top + M + 20.0)));
	}

	FVector2D SlotCentre(const FVector2D& Hub, int32 Slot, int32 Slots, float Radius)
	{
		const float A = FMath::DegreesToRadians(-90.f + Slot * 360.f / Slots);
		return Hub + FVector2D(FMath::Cos(A), FMath::Sin(A)) * Radius;
	}

	FSlateRect PickerLabelBox(const FVector2D& Hub)
	{
		return FSlateRect((float)Hub.X - 150.f, (float)Hub.Y + 44.f, (float)Hub.X + 150.f, (float)Hub.Y + 82.f);
	}
}

// --- layout -------------------------------------------------------------------------------------------

FSlateRect SDragonChart::SheetRectFor(const FVector2D& Size) const
{
	static FDragonTuned TitleH(TEXT("Chart.TitleH"), 56.f);
	static FDragonTuned ReadoutH(TEXT("Chart.ReadoutH"), 46.f);
	static FDragonTuned Gap(TEXT("Chart.Gap"), 36.f);
	const float W = (float)Size.X, H = (float)Size.Y;
	const float PanelW = PanelWidthFor(Size);
	// SYS_UI §8.5: square, side = min(H x 0.80, W - panel - margins); here the page's own height less
	// the title and readout rows (the hub's tabs and action bar are already outside this widget).
	const float Avail = H - TitleH.Get() - ReadoutH.Get();
	const float Sz = FMath::Max(FMath::Min(Avail, W - PanelW - Gap.Get() - 32.f), 64.f);
	const float X = FMath::Max((W - (Sz + Gap.Get() + PanelW)) * 0.5f, 0.f);
	const float Y = TitleH.Get() + FMath::Max((Avail - Sz) * 0.5f, 0.f);
	return FSlateRect(X, Y, X + Sz, Y + Sz);
}

FSlateRect SDragonChart::PanelRectFor(const FVector2D& Size) const
{
	static FDragonTuned Gap(TEXT("Chart.Gap"), 36.f);
	const FSlateRect S = SheetRectFor(Size);
	const float X = S.Right + Gap.Get();
	return FSlateRect(X, S.Top, X + PanelWidthFor(Size), S.Bottom);
}

FSlateRect SDragonChart::LegendRowRect(const FVector2D& Size, int32 Row) const
{
	return LegendRowFromPanel(PanelRectFor(Size), Row);
}

int32 SDragonChart::PickerSlotAt(const FVector2D& Local) const
{
	if (!Picker.bOpen) return -1;
	const FDragonChartPainter::FView V = ViewFor(CachedSize);
	const FVector2D Hub = PickerHub(V, Picker.AtUV);
	if (FVector2D::Distance(Local, Hub) <= GPickerHubR) return -2;
	if (Picker.Stage == 2) return InRect(PickerLabelBox(Hub), Local) ? -2 : -1;
	const int32 Slots = Picker.Stage == 0 ? 8 : 4;
	const float Radius = Picker.Stage == 0 ? GPickerShapeR : GPickerInkR;
	for (int32 i = 0; i < Slots; ++i)
		if (FVector2D::Distance(Local, SlotCentre(Hub, i, Slots, Radius)) <= GPickerSlotR + 3.f) return i;
	return -1;
}

// --- paint -------------------------------------------------------------------------------------------

int32 SDragonChart::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const FVector2D Size = AllottedGeometry.GetLocalSize();
	const FDragonChartPainter::FView V = ViewFor(Size);
	const FSlateRect Sheet = V.SheetLocal;
	const float MX = Sheet.Left, MY = Sheet.Top, Sz = (float)RectSide(Sheet);
	const double Now = DragonUINow();
	const bool bReduced = FDragonUIStyle::IsReducedMotion();
	const bool bCharcoal = Frame.Sheet == EDragonChartSheet::Charcoal;
	const bool bEagle = Frame.Sheet == EDragonChartSheet::Eagle;
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);
	const FLinearColor Night = FDragonUIStyle::Color(EDragonColor::Night);
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor InkC = FDragonUIStyle::Color(EDragonColor::Ink);

	// A soft shadow, so the hide lies on the glass instead of floating on it.
	P.SoftRect(MX, MY + 8.f, Sz, Sz, 26.f, FDragonPainter::WithA(Night, 0.5f));
	P.NextLayer();

	// The sheet itself: vellum, fog, heat, trail, marks, labels, the dragon.
	FDragonChartPainter::PaintSheet(P, Frame, V, Now, bReduced);
	P.NextLayer();

	// On the sheet: the hovered thing's ring, the pad's soft cursor.
	P.PushClip(Sheet);
	{
		const FLinearColor Accent = bEagle ? Bronze : FDragonUIStyle::Color(EDragonColor::MadderInk);
		if (Hover.Kind != FHover::EKind::None && !Picker.bOpen)
		{
			const FVector2D H = V.UVToLocal(Hover.UV);
			const float R = Hover.Kind == FHover::EKind::Island ? 22.f : 17.f;
			P.Ring((float)H.X, (float)H.Y, R, FDragonPainter::WithA(Accent, 0.9f), 1.5f);
			if (HoldPinId != 0 && HoldPinId == Hover.PinId && HoldStartedAt >= 0.0)
			{
				// The pin's removal fills round it as [X] is held.
				const float T = FMath::Clamp((float)((Now - HoldStartedAt) / 0.4), 0.f, 1.f);
				P.Arc((float)H.X, (float)H.Y, R + 4.f, -UE_HALF_PI, -UE_HALF_PI + 2.f * UE_PI * T, FDragonUIStyle::Color(EDragonColor::Ember), 2.5f);
			}
		}
		if (bPadCursor && !Picker.bOpen && !bLegendFocus && !bShotView)
		{
			// A small ring with four ticks, the accent when it has caught something.
			const FLinearColor Base = bEagle ? Frost : InkC;
			const FLinearColor C = Hover.Kind != FHover::EKind::None ? Accent : Base;
			const float CX = (float)Cursor.X, CY = (float)Cursor.Y;
			P.Ring(CX, CY, 10.f, FDragonPainter::WithA(bEagle ? Night : FDragonUIStyle::Color(EDragonColor::Vellum), 0.55f), 3.f);
			P.Ring(CX, CY, 9.f, C, 1.5f);
			P.Line(CX - 16.f, CY, CX - 12.f, CY, C, 1.5f);
			P.Line(CX + 12.f, CY, CX + 16.f, CY, C, 1.5f);
			P.Line(CX, CY - 16.f, CX, CY - 12.f, C, 1.5f);
			P.Line(CX, CY + 12.f, CX, CY + 16.f, C, 1.5f);
		}
	}
	P.PopClip();
	P.NextLayer();

	// The frame: a hairline on the edge and ring-chain corners (one ornament per edge, M1C round 1).
	const FLinearColor Hair = FDragonUIStyle::Color(EDragonColor::Hairline);
	P.Line(MX, MY, MX + Sz, MY, Hair);
	P.Line(MX, MY + Sz, MX + Sz, MY + Sz, Hair);
	P.Line(MX, MY, MX, MY + Sz, Hair);
	P.Line(MX + Sz, MY, MX + Sz, MY + Sz, Hair);
	P.Corners(MX - 8.f, MY - 8.f, Sz + 16.f, Sz + 16.f, 40.f, FDragonPainter::WithA(Bronze, 0.85f));
	P.NextLayer();

	// The rose: Eagle always; on Ink only when zoomed in past the baked one (its SE corner); none on bare hide.
	if (!bCharcoal)
	{
		const FVector2D Baked = V.UVToLocal(GBakedRoseUV);
		const bool bBakedShown = !bEagle && InRect(Sheet, Baked);
		if (bEagle || (V.Zoom >= 3.f && !bBakedShown))
		{
			const float R = 46.f, RX = MX + Sz - R - 22.f, RY = MY + Sz - R - 22.f;
			const FLinearColor RC = bEagle ? FDragonPainter::WithA(Bronze, 0.9f) : FDragonUIStyle::Color(EDragonColor::Ink, 0.85f);
			P.Img(EDragonTex::Ring, RX - R, RY - R, 2.f * R, 2.f * R, RC);
			P.Knot(RX, RY, 30.f, RC);
			P.Line(RX, RY - R + 4.f, RX, RY - R - 4.f, bEagle ? Frost : InkC, 1.5f);
			P.Txt(NorthStr, RX, RY - R - 24.f, EDragonType::H3, bEagle ? Frost : InkC, 0.5f, bEagle ? EDragonTextFx::Outline : EDragonTextFx::None, 18.f);
		}
	}

	// The title above the sheet: none on bare hide (Mór has not put her hand to it yet).
	if (!bCharcoal)
	{
		const FString& Title = bEagle ? TitleEagle : TitleInk;
		P.Txt(Title, MX, MY - 50.f, EDragonType::H2, Frost, 0.f, EDragonTextFx::Shadow, 28.f);
	}
	if (Frame.InkReveal01 >= 0.f)
	{
		// The hand-over's caption, fading in and out across the reveal.
		const float T = Frame.InkReveal01;
		const float A = FMath::Clamp(FMath::Min(T / 0.15f, (1.f - T) / 0.25f), 0.f, 1.f);
		P.Txt(Str.InkReveal, MX + Sz, MY - 46.f, EDragonType::ProseItalic, FDragonPainter::WithA(Bronze, A), 1.f, EDragonTextFx::Shadow, 22.f);
	}

	// Under the sheet: the readout (left) and the scale bar (right).
	if (!ReadoutStr.IsEmpty())
		P.Txt(ReadoutStr, MX, MY + Sz + 14.f, EDragonType::Small, Mist, 0.f, EDragonTextFx::Shadow);
	{
		const double KmPerPx = Frame.TerrainSizeM / 1000.0 / FMath::Max((double)V.Zoom, 0.01) / FMath::Max((double)Sz, 1.0);
		const double Probe = KmPerPx * 120.0;
		const int32 Pick = Probe > 4.0 ? 3 : Probe > 1.6 ? 2 : Probe > 0.8 ? 1 : 0;
		const float Km = Pick == 3 ? 5.f : Pick == 2 ? 2.f : Pick == 1 ? 1.f : 0.5f;
		const float Len = (float)(Km / KmPerPx);
		const float BX1 = MX + Sz, BX0 = BX1 - Len, BY = MY + Sz + 32.f;
		P.Line(BX0, BY, BX1, BY, Frost, 1.5f);
		P.Line(BX0, BY - 6.f, BX0, BY + 2.f, Frost, 1.5f);
		P.Line(BX1, BY - 6.f, BX1, BY + 2.f, Frost, 1.5f);
		P.Txt(ScaleStr[Pick], BX0 - 10.f, BY - 10.f, EDragonType::Small, Frost, 1.f, EDragonTextFx::Shadow);
	}
	P.NextLayer();

	// The side panel (card and legend), then the picker over everything on the sheet.
	PaintPanel(P, PanelRectFor(Size), Now);
	P.NextLayer();
	if (Picker.bOpen) PaintPicker(P, V);

	return P.EndLayer();
}

void SDragonChart::PaintPanel(FDragonPainter& P, const FSlateRect& Panel, double Now) const
{
	const float PX = Panel.Left, PY = Panel.Top, PW = (float)RectSide(Panel), PH = Panel.Bottom - Panel.Top;
	if (PW < 120.f || PH < 200.f) return;
	const bool bCharcoal = Frame.Sheet == EDragonChartSheet::Charcoal;
	const bool bPad = DragonWidgets::GlyphDevice() == EUiInputDevice::Gamepad;
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Faint = FDragonUIStyle::Color(EDragonColor::Faint);
	const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);
	const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);

	P.Panel(PX, PY, PW, PH, 1.f);
	P.NextLayer();

	const float X = PX + 22.f, Wd = PW - 44.f;
	const float LegendTop = Panel.Bottom - LegendHeight();
	const float CardBottom = LegendTop - 12.f;

	// --- the card ----------------------------------------------------------------------------------
	float Y = PY + 22.f;
	if (Hover.Kind != FHover::EKind::None)
	{
		Y += (float)P.Txt(Hover.Title, X, Y, EDragonType::H2, Frost, 0.f, EDragonTextFx::Shadow, 26.f).Y + 2.f;
		if (!Hover.Gloss.IsEmpty()) Y += (float)P.Txt(Hover.Gloss, X, Y, EDragonType::ProseItalic, Mist, 0.f, EDragonTextFx::None, 18.f).Y + 4.f;
		P.Line(X, Y + 4.f, X + Wd, Y + 4.f, FDragonUIStyle::Color(EDragonColor::BronzeDim, 0.8f), 1.f);
		Y += 14.f;
		const FString* Lines[3] = { &Hover.Line1, &Hover.Line2, &Hover.Line3 };
		for (int32 i = 0; i < 3; ++i)
		{
			if (Lines[i]->IsEmpty()) continue;
			const FLinearColor C = i == 2 ? FDragonUIStyle::Color(EDragonColor::Madder) : i == 0 ? Frost : Mist;
			Y += (float)P.Txt(*Lines[i], X, Y, EDragonType::Body, C, 0.f, EDragonTextFx::None, 17.f).Y + 4.f;
		}

		// The hints at the card's foot: [Y] Track / Stop tracking, [X] Pin / Remove pin (held).
		const float HY = CardBottom - 30.f;
		float HX = X;
		if (Hover.Kind == FHover::EKind::Pin || !bCharcoal)
		{
			HX += (float)P.Glyph(EDragonAction::MenuTertiary, HX, HY, 22.f, Frost).X + 8.f;
			HX += (float)P.Txt(Hover.bTracked ? Str.Untrack : Str.Track, HX, HY + 1.f, EDragonType::Body, Frost, 0.f, EDragonTextFx::None, 16.f).X + 22.f;
		}
		const bool bPinHover = Hover.Kind == FHover::EKind::Pin;
		const float Hold = (bPinHover && HoldPinId == Hover.PinId && HoldStartedAt >= 0.0) ? FMath::Clamp((float)((Now - HoldStartedAt) / 0.4), 0.f, 1.f) : -1.f;
		HX += (float)P.Glyph(EDragonAction::MenuSecondary, HX, HY, 22.f, Frost, 0.f, bPinHover, Hold).X + 8.f;
		P.Txt(bPinHover ? Str.Unpin : Str.Pin, HX, HY + 1.f, EDragonType::Body, Frost, 0.f, EDragonTextFx::None, 16.f);
	}
	else
	{
		// Nothing under the cursor: the charcoal's note (bare hide), then the chart's own keys.
		if (bCharcoal)
			Y += (float)P.Txt(Str.CharcoalNote, X, Y, EDragonType::ProseItalic, Mist, 0.f, EDragonTextFx::None, 19.f).Y + 14.f;
		const FKey StyleKey = bPad ? EKeys::Gamepad_LeftThumbstick : EKeys::G;
		const FKey MeKey = bPad ? EKeys::Gamepad_RightThumbstick : EKeys::H;
		float GX = X;
		GX += (float)P.GlyphKey(MeKey, GX, Y, 22.f, Frost).X + 8.f;
		P.Txt(Str.Me, GX, Y + 1.f, EDragonType::Body, Frost, 0.f, EDragonTextFx::None, 16.f);
		Y += 34.f;
		GX = X;
		GX += (float)P.GlyphKey(StyleKey, GX, Y, 22.f, Frost).X + 8.f;
		P.Txt(Str.StyleHint, GX, Y + 1.f, EDragonType::Body, Frost, 0.f, EDragonTextFx::None, 16.f);
		Y += 34.f;
		GX = X;
		GX += (float)P.Glyph(EDragonAction::MenuSecondary, GX, Y, 22.f, Frost).X + 8.f;
		P.Txt(Str.Pin, GX, Y + 1.f, EDragonType::Body, Frost, 0.f, EDragonTextFx::None, 16.f);
	}

	// --- the legend -----------------------------------------------------------------------------------
	P.Line(PX + 14.f, LegendTop, PX + PW - 14.f, LegendTop, FDragonUIStyle::Color(EDragonColor::Hairline), 1.f);
	P.Txt(Str.Legend, X, LegendTop + 14.f, EDragonType::Eyebrow, Bronze, 0.f, EDragonTextFx::None);
	if (!bPad) P.GlyphKey(EKeys::L, PX + PW - 22.f, LegendTop + 10.f, 20.f, Mist, 1.f);

	// The mouse's row (hover) or the focused row (keys, pad cursor) carries the Ember accent.
	int32 Hot = bLegendFocus ? LegendRow : -1;
	if (Hot < 0 && bMouseInside && !bPadCursor)
		for (int32 Row = 0; Row < GLegendRows; ++Row)
			if (InRect(LegendRowFromPanel(Panel, Row), Cursor)) { Hot = Row; break; }

	for (int32 Row = 0; Row < GLegendRows; ++Row)
	{
		const FSlateRect R = LegendRowFromPanel(Panel, Row);
		const float RY = R.Top, RH = R.Bottom - R.Top, CY = RY + RH * 0.5f;
		const EDragonChartLayer L = (EDragonChartLayer)FMath::Clamp(Row - 1, 0, (int32)EDragonChartLayer::Count - 1);
		const bool bInkOnly = Row > 0 && (L == EDragonChartLayer::Story || L == EDragonChartLayer::Places || L == EDragonChartLayer::Hunters);
		const bool bGrey = bInkOnly && bCharcoal;
		const bool bOn = Row == 0 || (!bGrey && IsLayerOn(L));
		const FLinearColor C = bGrey ? Faint : bOn ? Frost : Mist;
		if (Row == Hot)
		{
			P.Rect(R.Left, RY, R.Right - R.Left, RH, FDragonUIStyle::Color(EDragonColor::Ember, 0.10f));
			P.Diamond(R.Left + 4.f, CY, 4.f, Ember, true);
		}
		ChartGlyph(P, LegendIcon(Row, Style), R.Left + 26.f, CY, 24.f, C);
		const FString& Name = Row == 0 ? StyleNames[Style == EDragonChartStyle::Eagle ? 1 : 0] : LayerNames[(int32)L];
		P.Txt(Name, R.Left + 46.f, CY - 10.f, EDragonType::Body, C, 0.f, EDragonTextFx::None, 17.f);
		if (Row == 0)
		{
			// The style row: its key (G / L3) on the right.
			P.GlyphKey(bPad ? EKeys::Gamepad_LeftThumbstick : EKeys::G, R.Right - 4.f, CY - 10.f, 20.f, Mist, 1.f);
			continue;
		}
		// Show/hide: a filled Bronze diamond when on, a hollow one when off; the count beside it.
		P.Diamond(R.Right - 10.f, CY, 5.f, bGrey ? Faint : bOn ? Bronze : Mist, bOn && !bGrey, 1.2f);
		if (!bGrey && !CountStr[(int32)L].IsEmpty())
			P.Txt(CountStr[(int32)L], R.Right - 26.f, CY - 9.f, EDragonType::Small, Mist, 1.f, EDragonTextFx::None);
	}
	if (bCharcoal)
	{
		const FSlateRect Last = LegendRowFromPanel(Panel, GLegendRows - 1);
		P.Txt(Str.CharcoalNote, X, Last.Bottom + 6.f, EDragonType::Small, Faint, 0.f, EDragonTextFx::None);
	}
}

void SDragonChart::PaintPicker(FDragonPainter& P, const FDragonChartPainter::FView& V) const
{
	const FVector2D Hub = PickerHub(V, Picker.AtUV);
	const FVector2D Spot = V.UVToLocal(Picker.AtUV);
	const float HX = (float)Hub.X, HY = (float)Hub.Y;
	const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
	const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
	const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
	const FLinearColor Vellum = FDragonUIStyle::Color(EDragonColor::Vellum);
	const FLinearColor Night = FDragonUIStyle::Color(EDragonColor::Night);
	const int32 Stage = FMath::Clamp(Picker.Stage, 0, 2);

	// A dark pool for the ring, and a thread from the hub to the pin's spot when the hub was moved.
	P.SoftEllipse(HX, HY, 150.f, 150.f, FDragonPainter::WithA(Night, 0.72f));
	P.NextLayer();
	if (FVector2D::Distance(Hub, Spot) > 6.0)
		P.Line(HX, HY, (float)Spot.X, (float)Spot.Y, FDragonPainter::WithA(Frost, 0.5f), 1.f);
	P.Diamond((float)Spot.X, (float)Spot.Y, 4.f, Ember, true);

	P.Txt(Str.PickerTitle[Stage], HX, HY - 122.f, EDragonType::Eyebrow, FDragonUIStyle::Color(EDragonColor::Bronze), 0.5f, EDragonTextFx::Shadow);

	// The hub: the pin as it will be.
	P.Disc(HX, HY, GPickerHubR, Vellum);
	P.NextLayer();
	ChartGlyph(P, PinIcon(Picker.Shape), HX, HY, 34.f, InkPigment(Picker.Ink));

	if (Stage < 2)
	{
		const int32 Slots = Stage == 0 ? 8 : 4;
		const float Radius = Stage == 0 ? GPickerShapeR : GPickerInkR;
		const int32 Sel = Stage == 0 ? Picker.Shape : Picker.Ink;
		// Vellum discs on one layer, what sits on them on the next (Slate does not keep the order of
		// a batch's quads within a layer).
		for (int32 i = 0; i < Slots; ++i)
		{
			const FVector2D C = SlotCentre(Hub, i, Slots, Radius);
			P.Disc((float)C.X, (float)C.Y, GPickerSlotR, FDragonPainter::WithA(Vellum, Stage == 1 || i == Sel ? 1.f : 0.82f));
		}
		P.NextLayer();
		for (int32 i = 0; i < Slots; ++i)
		{
			const FVector2D C = SlotCentre(Hub, i, Slots, Radius);
			// A shape in the chosen ink, or an ink swatch: the pigment on a vellum rim.
			if (Stage == 0) ChartGlyph(P, PinIcon(i), (float)C.X, (float)C.Y, 28.f, InkPigment(Picker.Ink));
			else P.Disc((float)C.X, (float)C.Y, GPickerSlotR - 5.f, InkPigment(i));
			if (i == Sel) P.Ring((float)C.X, (float)C.Y, GPickerSlotR + 3.f, Ember, 2.f);
		}
		const FString& Name = Stage == 0 ? Str.Shapes[FMath::Clamp(Picker.Shape, 0, 7)] : Str.Inks[FMath::Clamp(Picker.Ink, 0, 3)];
		P.Txt(Name, HX, HY + Radius + 30.f, EDragonType::Body, Frost, 0.5f, EDragonTextFx::Shadow, 17.f);
		return;
	}

	// The label: typed (keyboard), or one of eight presets (pad).
	const FSlateRect Box = PickerLabelBox(Hub);
	const float BW = Box.Right - Box.Left, BH = Box.Bottom - Box.Top;
	P.Rect(Box.Left, Box.Top, BW, BH, FDragonPainter::WithA(Night, 0.8f));
	P.Line(Box.Left, Box.Bottom, Box.Right, Box.Bottom, FDragonUIStyle::Color(EDragonColor::Bronze), 1.5f);
	P.NextLayer();
	const float TY = Box.Top + 8.f;
	if (Picker.Preset >= 0)
	{
		const float CX = (Box.Left + Box.Right) * 0.5f;
		P.Txt(Str.Presets[FMath::Clamp(Picker.Preset, 0, 7)], CX, TY, EDragonType::Body, Frost, 0.5f, EDragonTextFx::None, 18.f);
		const FVector2D L[3] = { FVector2D(Box.Left + 10.f, Box.Top + BH * 0.5f), FVector2D(Box.Left + 18.f, Box.Top + BH * 0.5f - 6.f), FVector2D(Box.Left + 18.f, Box.Top + BH * 0.5f + 6.f) };
		const FVector2D R[3] = { FVector2D(Box.Right - 10.f, Box.Top + BH * 0.5f), FVector2D(Box.Right - 18.f, Box.Top + BH * 0.5f + 6.f), FVector2D(Box.Right - 18.f, Box.Top + BH * 0.5f - 6.f) };
		P.Tris(MakeArrayView(L), Mist);
		P.Tris(MakeArrayView(R), Mist);
		P.Txt(Str.PadHint, HX, Box.Bottom + 10.f, EDragonType::Small, Mist, 0.5f, EDragonTextFx::Shadow);
	}
	else
	{
		const float TX = Box.Left + 12.f;
		float W = 0.f;
		if (!Picker.Label.IsEmpty())
			W = (float)P.Txt(Picker.Label, TX, TY, EDragonType::Body, Frost, 0.f, EDragonTextFx::None, 18.f).X;
		// A caret blinking once a second (steady under Reduce Motion).
		const bool bCaret = FDragonUIStyle::IsReducedMotion() || FMath::Fmod(DragonUINow(), 1.0) < 0.6;
		if (bCaret) P.Line(TX + W + 2.f, TY + 2.f, TX + W + 2.f, TY + 22.f, Ember, 1.5f);
		P.Txt(Str.TypeHint, HX, Box.Bottom + 10.f, EDragonType::Small, Mist, 0.5f, EDragonTextFx::Shadow);
	}
}
