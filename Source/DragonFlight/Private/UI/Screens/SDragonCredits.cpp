#include "UI/Screens/SDragonCredits.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIData.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonActionBar.h"
#include "DragonIds.h"
#include "Widgets/SOverlay.h"

// The credits are one painted roll: laid out once into absolute offsets, then drawn at Y - Scroll
// each frame with only the visible lines touched. A steady 40 px/s scroll must never hitch on a
// relayout, so nothing here measures text per frame.

namespace
{
	constexpr float SpeedPxS = 40.f;
	constexpr float FastMul = 4.f;
	// 120 px alpha masks at both ends of the roll: a line is gone by the time its top reaches y 0, and
	// gone again before y 940 so nothing scrolls through the action bar's row (round 1, item 13).
	constexpr float FadeTop = 120.f;
	constexpr float FadeBottom = 120.f;
	constexpr float BottomClear = 140.f;        // the action bar's row and air above it
	constexpr float StartRow = 0.36f;           // the wordmark's place on the first frame
	constexpr float NameColumnW = 1100.f;

	FText Str(const TCHAR* Key) { return FDragonStrings::Get(FName(Key)); }
}

void SDragonCredits::Construct(const FArguments& InArgs)
{
	FDragonUIData::Credits(Sections);
	ForceVolatile(true);   // the roll is painted at a new offset every frame
	SetScreenContent(
		SNew(SOverlay)
		+ SOverlay::Slot().HAlign(HAlign_Fill).VAlign(VAlign_Bottom).Padding(FMargin(96.f, 0.f, 96.f, 36.f))
		[
			SNew(SDragonActionBar)
			.bRule(false)   // over the live flyover: no hairline across the scene (round 1, item 13)
			.Items_Lambda([this]()
			{
				TArray<FDragonActionBarItem> Out;
				GetActionBar(Out);
				return Out;
			})
			.OnAction_Lambda([this](EDragonAction Action)
			{
				if (Action == EDragonAction::MenuBack)
				{
					if (UDragonUISubsystem* UI = GetUI()) UI->Pop();
				}
			})
		]);
}

void SDragonCredits::OnActivated(const FDragonScreenArgs& Args, bool bFirst)
{
	SDragonScreen::OnActivated(Args, bFirst);
	if (!bFirst) return;
	if (!bFrozen) Scroll = 0.f;
	bFast = false;
}

TSharedPtr<SWidget> SDragonCredits::GetInitialFocus() const
{
	return ConstCastSharedRef<SDragonCredits>(SharedThis(this));
}

void SDragonCredits::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	FDragonActionBarItem Fast;
	Fast.Action = (uint8)EDragonAction::MenuAccept;
	Fast.Label = Str(TEXT("ui.credits.ui.faster"));
	Fast.bHold = true;
	Out.Add(Fast);
	FDragonActionBarItem Back;
	Back.Action = (uint8)EDragonAction::MenuBack;
	Back.Label = Str(TEXT("ui.fe.bar.back"));
	Out.Add(Back);
}

void SDragonCredits::Layout(float InViewH)
{
	ViewH = InViewH;
	LayoutSerial = FDragonUIStyle::GetSerial();
	const float S = FDragonUIStyle::TextScale();
	Lines.Reset();
	auto Add = [this](float Y, ELine Kind, const FString& Text = FString(), const FString& Sub = FString())
	{
		FLine L;
		L.Y = Y;
		L.Kind = Kind;
		L.Text = Text;
		L.Sub = Sub;
		Lines.Add(MoveTemp(L));
	};

	float Y = ViewH * StartRow;
	Add(Y, ELine::Title, FDragonUIStyle::GameTitle().ToString());
	Y += 88.f;
	Add(Y, ELine::Rule);
	Y += 46.f;
	Add(Y, ELine::Tag, FDragonUIStyle::TagLine().ToString());
	Y += 150.f;

	for (int32 i = 0; i < Sections.Num(); ++i)
	{
		const FUiCreditSection& Sec = Sections[i];
		Add(Y, ELine::Heading, Sec.Heading.ToString());
		Y += 46.f * S;
		for (const FText& Line : Sec.Lines)
		{
			// "Name — what they made": the name in Body, the work under it in Small.
			const FString Full = Line.ToString();
			FString Name, Work;
			if (!Full.Split(TEXT(" \x2014 "), &Name, &Work))
			{
				Name = Full;
				Work.Reset();
			}
			Add(Y, ELine::Name, Name, Work);
			Y += (Work.IsEmpty() ? 30.f : 52.f) * S;
		}
		Y += 34.f;
		if (i + 1 < Sections.Num())
		{
			Add(Y, ELine::Rule);
			Y += 74.f;
		}
	}
	Y += 120.f;
	Add(Y, ELine::End);
	Y += 54.f;
	ThanksY = Y;
	Add(Y, ELine::Thanks, Str(TEXT("ui.credits.ui.thanks")).ToString());
	ContentH = Y + 60.f;
}

float SDragonCredits::MaxScroll() const
{
	// The roll stops with the thanks line in the middle of the screen.
	return FMath::Max(0.f, ThanksY - ViewH * 0.5f);
}

void SDragonCredits::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SDragonScreen::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	const float H = (float)AllottedGeometry.GetLocalSize().Y;
	if (H > 0.f && (Lines.Num() == 0 || !FMath::IsNearlyEqual(H, ViewH, 0.5f) || LayoutSerial != FDragonUIStyle::GetSerial())) Layout(H);
	if (bFrozen) return;
	// The roll waits for the screen's own entrance, then moves at a reading pace.
	if (DragonUINow() - ActivatedAt < 1.2) return;
	Scroll = FMath::Clamp(Scroll + SpeedPxS * (bFast ? FastMul : 1.f) * InDeltaTime, 0.f, MaxScroll());
}

FReply SDragonCredits::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (DragonWidgets::IsAccept(InKeyEvent))
	{
		bFast = true;
		return FReply::Handled();
	}
	const FDragonActions& Act = FDragonActions::Get();
	const FKey Key = InKeyEvent.GetKey();
	if (Act.Matches(Key, EDragonAction::MenuDown) || Act.Matches(Key, EDragonAction::MenuUp))
	{
		// The D-pad scrubs a few lines at a time, either way.
		const float Dir = Act.Matches(Key, EDragonAction::MenuDown) ? 1.f : -1.f;
		Scroll = FMath::Clamp(Scroll + Dir * 160.f, 0.f, MaxScroll());
		bFrozen = false;
		return FReply::Handled();
	}
	return SDragonScreen::OnKeyDown(MyGeometry, InKeyEvent);
}

FReply SDragonCredits::OnKeyUp(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	if (DragonWidgets::IsAccept(InKeyEvent))
	{
		bFast = false;
		return FReply::Handled();
	}
	return SDragonScreen::OnKeyUp(MyGeometry, InKeyEvent);
}

FReply SDragonCredits::OnMouseWheel(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent)
{
	Scroll = FMath::Clamp(Scroll - MouseEvent.GetWheelDelta() * 90.f, 0.f, MaxScroll());
	return FReply::Handled();
}

int32 SDragonCredits::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W(), H = P.H();
	const float CX = W * 0.5f;
	P.PushAlpha(1.f);   // presence comes from the base (render opacity on the whole screen)

	// Over the flyover a wash keeps the names legible; after the last chapter it rolls over Night.
	P.Rect(0.f, 0.f, W, H, FDragonUIStyle::Color(EDragonColor::Night, ScreenArgs.bFromFrontEnd ? 0.58f : 1.f));
	if (ScreenArgs.bFromFrontEnd)
	{
		// The roll's own column: a centred 960 px Scrim (000306 @ 0.55) feathered 160 px either side,
		// so a name over bright cloud or the passing dragon still reads; and a Night fade over the top
		// 220 px, so lines dissolve before the edge instead of sitting on the sky (round 2, item 9).
		const FLinearColor Sc = FDragonUIStyle::Token(TEXT("000306"), 0.55f);
		const FLinearColor ScClear = FDragonUIStyle::WithAlpha(Sc, 0.f);
		const float ColW = 960.f, Feather = 240.f;   // (160 px read as two pillars against bright sky)
		const float L0 = CX - ColW * 0.5f;
		P.RectH(L0 - Feather, 0.f, Feather, H, ScClear, Sc);
		P.Rect(L0, 0.f, ColW, H, Sc);
		P.RectH(L0 + ColW, 0.f, Feather, H, Sc, ScClear);
		P.NextLayer();
	}
	P.NextLayer();

	for (const FLine& L : Lines)
	{
		const float Y = L.Y - Scroll;
		if (Y < -120.f || Y > H + 40.f) continue;
		// Lines arrive from below and leave at the top through soft fades, never hard edges.
		const float A = FMath::Clamp(FMath::Min(Y / FadeTop, (H - BottomClear - Y) / FadeBottom), 0.f, 1.f);
		if (A <= 0.f) continue;
		P.PushAlpha(A);
		switch (L.Kind)
		{
		case ELine::Title:
			P.Txt(L.Text, CX, Y, EDragonType::Display, FDragonUIStyle::Color(EDragonColor::Frost), 0.5f, EDragonTextFx::Shadow);
			break;
		case ELine::Tag:
			P.Txt(L.Text, CX, Y, EDragonType::Eyebrow, FDragonUIStyle::Color(EDragonColor::Mist), 0.5f, EDragonTextFx::None);
			break;
		case ELine::Rule:
			P.RuleInk(CX, Y, 420.f, 1.f, FDragonUIStyle::Color(EDragonColor::BronzeDim));
			break;
		case ELine::Heading:
			P.Txt(L.Text, CX, Y, EDragonType::H3, FDragonUIStyle::Color(EDragonColor::Bronze), 0.5f, EDragonTextFx::Shadow);
			break;
		case ELine::Name:
			P.PushClip(FSlateRect(CX - NameColumnW * 0.5f, Y - 4.f, CX + NameColumnW * 0.5f, Y + 60.f));
			P.Txt(L.Text, CX, Y, EDragonType::Body, FDragonUIStyle::Color(EDragonColor::Frost), 0.5f, EDragonTextFx::Shadow);
			if (!L.Sub.IsEmpty()) P.Txt(L.Sub, CX, Y + 24.f, EDragonType::Small, FDragonUIStyle::Color(EDragonColor::Mist), 0.5f, EDragonTextFx::None);
			P.PopClip();
			break;
		case ELine::End:
			P.Knot(CX, Y, 48.f, FDragonUIStyle::Color(EDragonColor::Bronze));
			break;
		case ELine::Thanks:
			P.Txt(L.Text, CX, Y, EDragonType::ProseItalic, FDragonUIStyle::Color(EDragonColor::Frost), 0.5f, EDragonTextFx::Shadow, 24.f);
			break;
		}
		P.PopAlpha();
	}
	P.PopAlpha();
	// Over the lines: the top 220 px fade from Night @ 0.85 to clear (round 2, item 9).
	P.NextLayer();
	P.RectV(0.f, 0.f, W, 220.f, FDragonUIStyle::Color(EDragonColor::Night, 0.85f), FDragonUIStyle::Color(EDragonColor::Night, 0.f));
	return SDragonScreen::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, P.EndLayer() + 1, InWidgetStyle, bParentEnabled);
}
