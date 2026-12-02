#include "UI/Screens/SDragonChartPage.h"
#include "UI/Widgets/SDragonPanel.h"
#include "UI/Widgets/SDragonText.h"
#include "UI/Widgets/SDragonRule.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"
#include "DragonIds.h"
#include "DragonFlight.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SSpacer.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Rendering/DrawElements.h"
#include "Widgets/Layout/SScrollBox.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "DragonHoard.h"
#include "DragonCoreBridge.h"
#include "DragonSketch.h"
#include "DragonStoryDirector.h"
#include "DragonWorldStateSubsystem.h"
#include "Engine/Texture2D.h"
#include "Styling/SlateBrush.h"
#include "Widgets/Images/SImage.h"

// SDragonCodexPage is declared in SDragonChartPage.h beside the chart page (both are Codex-register tabs).

namespace DragonHuntFolk { void Gather(UWorld* World, TArray<DragonHoard::FItem>& Out); }   // DragonHuntFolk.cpp

namespace
{
	const TCHAR* CodexId(EDragonHubTab Tab)
	{
		switch (Tab)
		{
		case EDragonHubTab::Saga: return TEXT("saga");
		case EDragonHubTab::Hoard: return TEXT("hoard");
		case EDragonHubTab::Folk: return TEXT("folk");
		case EDragonHubTab::Wildlife: return TEXT("wildlife");
		case EDragonHubTab::Lore: return TEXT("lore");
		default: return TEXT("saga");
		}
	}

	FText CodexStr(EDragonHubTab Tab, const TCHAR* Field)
	{
		return FDragonStrings::Get(FName(*FString::Printf(TEXT("ui.codex.%s.%s"), CodexId(Tab), Field)));
	}

	/**
	 * The category's mark, stamped on the leaf like a seal pressed into the page: two fine rings that
	 * ink themselves round (InkDraw, 360 ms), four small diamonds at the quarters, the Pictish-shape
	 * icon (Icons.json codex.<tab>) in faded ink at the centre. Also the page's focus target: a codex
	 * leaf with no entries still has to hold focus so Back and the tab keys reach the hub.
	 */
	class SDragonCodexSeal : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonCodexSeal) : _Px(176.f) {}
			SLATE_ARGUMENT(FName, Icon)
			SLATE_ARGUMENT(float, Px)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			Icon = InArgs._Icon;
			Px = InArgs._Px;
			DrawT.Snap(0.f);
			DrawT.Play(FDragonUIStyle::Motion(EDragonMotion::InkDraw));
			DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::InkDraw));
		}

		virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override { return FVector2D(Px, Px); }
		virtual bool SupportsKeyboardFocus() const override { return true; }

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const float T = DrawT.Value();
			const bool bReduced = FDragonUIStyle::IsReducedMotion();
			const float Draw = bReduced ? 1.f : T;
			const float CX = P.W() * 0.5f, CY = P.H() * 0.5f;
			const float R = FMath::Min(P.W(), P.H()) * 0.5f - 2.f;
			const FLinearColor Ink = FDragonUIStyle::Color(EDragonColor::InkFaded);

			// The rings draw from the top (north), clockwise, the inner one a beat behind the outer.
			const float Top = -UE_HALF_PI;
			P.PushAlpha(bReduced ? T : 1.f);
			if (Draw > 0.f) P.Arc(CX, CY, R, Top, Top + 2.f * UE_PI * Draw, FDragonPainter::WithA(Ink, 0.38f), 1.4f, 72);
			const float Inner = FMath::Clamp(Draw * 1.25f - 0.25f, 0.f, 1.f);
			if (Inner > 0.f) P.Arc(CX, CY, R - 7.f, Top, Top + 2.f * UE_PI * Inner, FDragonPainter::WithA(Ink, 0.22f), 1.f, 72);
			for (int32 q = 0; q < 4; ++q)
			{
				const float A = Top + q * UE_HALF_PI;
				P.Diamond(CX + FMath::Cos(A) * (R - 3.5f), CY + FMath::Sin(A) * (R - 3.5f), 3.5f, FDragonPainter::WithA(Ink, 0.5f * Draw), true);
			}
			P.NextLayer();
			// The mark settles in (0.96 -> 1, the scale ceiling is 1.04: SYS_UI §1.5) as the rings close.
			const float Scale = bReduced ? 1.f : FMath::Lerp(0.96f, 1.f, T);
			P.Icon(Icon, CX, CY, R * 1.08f * Scale, FDragonPainter::WithA(Ink, 0.62f * T));
			P.PopAlpha();
			return P.EndLayer();
		}

	private:
		FName Icon;
		float Px = 176.f;
		FDragonTween DrawT;
	};
}

void SDragonCodexPage::Construct(const FArguments& InArgs)
{
	Tab = InArgs._Tab;
	OnShown(NAME_None);
}

void SDragonCodexPage::OnShown(FName Page)
{
	// Rebuilt on every visit: the leaf's texts rise in, the seal inks itself, the count is current.
	const float Stagger = FDragonUIStyle::Motion(EDragonMotion::Stagger);
	const FText Title = CodexStr(Tab, TEXT("title"));
	// Epigraphs are two lines in the CSV, joined by a literal "\n" (a CSV field stays on one line).
	const FText Epigraph = FText::FromString(CodexStr(Tab, TEXT("epigraph")).ToString().Replace(TEXT("\\n"), TEXT("\n")));
	const FText Empty = CodexStr(Tab, TEXT("empty"));
	// Entries arrive with the codex systems (SYS_UI P5); until then every leaf is honestly empty. M4b: the Hoard's
	// leaf lists the keepsakes on his shelf, each with its three-line memory (STORY_BIBLE §3.6 item 4).
	TArray<DragonHoard::FItem> Items;
	UWorld* PageWorld = GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
	if (Tab == EDragonHubTab::Hoard && PageWorld) DragonHoard::GetHeld(PageWorld, Items);
	// M6a (IMPL_M6 §6.1): Folk ▸ Tíund: Reach, Heat, the stick-wall, doctrines, the Hands met, the gear read.
	if (Tab == EDragonHubTab::Folk && PageWorld) DragonHuntFolk::Gather(PageWorld, Items);
	// M5 (IMPL_M5 §5.5): the Saga leaf is the story so far (the journal's "j.*" entries, each a title and a
	// paragraph), Mór's deed-post, and the ink sketches; the Lore leaf the "lore.*" entries.
	TArray<FName> Sketches;
	FText DeedLine;
	if ((Tab == EDragonHubTab::Saga || Tab == EDragonHubTab::Lore) && PageWorld)
		if (const UDragonStoryDirector* SD = UDragonStoryDirector::Get(PageWorld))
		{
			TArray<FString> Saga, Lore;
			SD->GetJournal(Saga, Lore);
			for (const FString& Id : Tab == EDragonHubTab::Saga ? Saga : Lore)
			{
				DragonHoard::FItem I;
				I.Id = FName(*Id);
				I.Name = SD->ResolveText(TEXT("@") + Id + TEXT(".title"));
				I.Lines[0] = SD->ResolveText(TEXT("@") + Id + TEXT(".text"));
				Items.Add(I);
			}
			const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(PageWorld);
			if (Tab == EDragonHubTab::Saga && WS)
			{
				TArray<FString> Deeds;
				for (const auto& KV : WS->GetData().Flags)
				{
					const FString K = DragonBridge::ToF(KV.first);
					if (K.StartsWith(TEXT("deed.")) && K != TEXT("deed.count") && KV.second > 0) Deeds.Add(SD->ResolveText(TEXT("@") + K).ToString());
					if (K.StartsWith(TEXT("sketch.")) && K != TEXT("sketch.count") && KV.second > 0) Sketches.Add(FName(*K.Mid(7)));
				}
				if (Deeds.Num())
				{
					FFormatNamedArguments Args;
					Args.Add(TEXT("n"), FText::AsNumber(Deeds.Num()));
					Args.Add(TEXT("deeds"), FText::FromString(FString::Join(Deeds, TEXT("; "))));
					DeedLine = FDragonStrings::Format(TEXT("ui.codex.saga.deeds"), Args);
				}
			}
		}
	FText Count = FDragonStrings::Get(TEXT("ui.codex.count.none"));
	if (Items.Num() == 1) Count = FDragonStrings::Get(TEXT("ui.codex.count.one"));
	else if (Items.Num() > 1)
	{
		FFormatNamedArguments Args;
		Args.Add(TEXT("n"), FText::AsNumber(Items.Num()));
		Count = FDragonStrings::Format(TEXT("ui.codex.count.n"), Args);
	}
	TSharedRef<SVerticalBox> List = SNew(SVerticalBox);
	const float Mg = FDragonUIStyle::Space(EDragonSpace::M);
	for (int32 i = 0; i < Items.Num(); ++i)
	{
		const DragonHoard::FItem& I = Items[i];
		List->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, i ? Mg * 1.25f : 0.f, 0.f, 0.f)
		[
			SNew(SDragonText).Text(I.Name).Type(EDragonType::H3).Color(EDragonColor::WoadInk).Justify(ETextJustify::Center)
		];
		for (int32 L = 0; L < 3; ++L)
			if (!I.Lines[L].IsEmpty())
				List->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, Mg * 0.25f, 0.f, 0.f)
				[
					SNew(SBox).MaxDesiredWidth(760.f)
					[
						SNew(SDragonText).Text(I.Lines[L]).Type(EDragonType::ProseItalic).Color(EDragonColor::Ink).Justify(ETextJustify::Center).AutoWrap(true)
					]
				];
	}
	if (!DeedLine.IsEmpty())
		List->AddSlot().AutoHeight().HAlign(HAlign_Center).Padding(0.f, Mg * 1.25f, 0.f, 0.f)
		[
			SNew(SBox).MaxDesiredWidth(760.f)
			[
				SNew(SDragonText).Text(DeedLine).Type(EDragonType::ProseItalic).Color(EDragonColor::MadderInk).Justify(ETextJustify::Center).AutoWrap(true)
			]
		];
	SketchBrushes.Reset();
	if (Sketches.Num())
	{
		TSharedRef<SHorizontalBox> Row = SNew(SHorizontalBox);
		for (int32 k = FMath::Max(0, Sketches.Num() - 3); k < Sketches.Num(); ++k)
		{
			UTexture2D* T = DragonSketch::InkTexture(PageWorld, Sketches[k]);
			if (!T) continue;
			TSharedPtr<FSlateBrush> B = MakeShared<FSlateBrush>();
			B->SetResourceObject(T);
			B->ImageSize = FVector2D(240.f, 135.f);
			SketchBrushes.Add(B);
			Row->AddSlot().AutoWidth().Padding(Mg * 0.5f, 0.f)[ SNew(SImage).Image(B.Get()) ];
		}
		if (SketchBrushes.Num()) List->InsertSlot(0).AutoHeight().HAlign(HAlign_Center).Padding(0.f, 0.f, 0.f, Mg)[ Row ];
	}
	const FName IconName(*FString::Printf(TEXT("codex.%s"), CodexId(Tab)));
	const float M = FDragonUIStyle::Space(EDragonSpace::M);

	ChildSlot
	.HAlign(HAlign_Center)
	.VAlign(VAlign_Center)
	[
		// 1200 x 640: a page, not a slab (round 1, item 19).
		SNew(SBox)
		.WidthOverride(1200.f)
		.HeightOverride(640.f)
		[
			SNew(SDragonLeaf)
			.Padding(FMargin(96.f, 64.f))
			[
				SNew(SVerticalBox)
				+ SVerticalBox::Slot()
				.AutoHeight()
				.HAlign(HAlign_Center)
				[
					SAssignNew(Focusable, SDragonCodexSeal)
					.Icon(IconName)
					.Px(Items.Num() ? 64.f : 176.f)   // M5: a written leaf gives the seal's room to its entries
				]
				+ SVerticalBox::Slot()
				.AutoHeight()
				.HAlign(HAlign_Center)
				.Padding(0.f, M * 1.5f, 0.f, 0.f)
				[
					SNew(SDragonText)
					.Text(Title)
					.Type(EDragonType::H1)
					.Color(EDragonColor::WoadInk)
					.Justify(ETextJustify::Center)
					.bRise(true)
					.RiseDelay(0.12f)
				]
				+ SVerticalBox::Slot()
				.AutoHeight()
				.HAlign(HAlign_Center)
				.Padding(0.f, M, 0.f, 0.f)
				[
					SNew(SDragonRule)
					.Width(360.f)
					.Color(EDragonColor::InkFaded)
					.Delay(0.16f)
				]
				+ SVerticalBox::Slot()
				.AutoHeight()
				.HAlign(HAlign_Center)
				.Padding(0.f, M * 1.75f, 0.f, 0.f)
				[
					SNew(SBox)
					.MaxDesiredWidth(720.f)
					[
						SNew(SDragonText)
						.Text(Epigraph)
						.Type(EDragonType::ProseItalic)
						.Color(EDragonColor::Ink)
						.Justify(ETextJustify::Center)
						.AutoWrap(true)
						.bRise(true)
						.RiseDelay(0.12f + 2.f * Stagger)
					]
				]
				+ SVerticalBox::Slot()
				.FillHeight(1.f)
				.Padding(0.f, Items.Num() ? M : 0.f, 0.f, Items.Num() ? M : 0.f)
				[
					Items.Num() == 0 ? StaticCastSharedRef<SWidget>(SNew(SSpacer)) : StaticCastSharedRef<SWidget>(SNew(SScrollBox) + SScrollBox::Slot()[ List ])
				]
				+ SVerticalBox::Slot()
				.AutoHeight()
				.HAlign(HAlign_Center)
				[
					SNew(SDragonText)
					.Text(Count)
					.Type(EDragonType::Eyebrow)
					.Color(EDragonColor::InkFaded)
					.Justify(ETextJustify::Center)
					.bRise(true)
					.RiseDelay(0.12f + 4.f * Stagger)
				]
				+ SVerticalBox::Slot()
				.AutoHeight()
				.HAlign(HAlign_Center)
				.Padding(0.f, M * 0.5f, 0.f, 0.f)
				[
					SNew(SBox)
					.MaxDesiredWidth(600.f)
					.Visibility(Items.Num() ? EVisibility::Collapsed : EVisibility::Visible)
					[
						SNew(SDragonText)
						.Text(Empty)
						.Type(EDragonType::Small)
						.Color(EDragonColor::InkFaded)
						.Justify(ETextJustify::Center)
						.AutoWrap(true)
						.bRise(true)
						.RiseDelay(0.12f + 5.f * Stagger)
					]
				]
			]
		]
	];
}

TSharedPtr<SWidget> SDragonCodexPage::GetInitialFocus() const
{
	return Focusable;
}

void SDragonCodexPage::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	// Nothing to select on an empty leaf: the hub adds Resume, the tab bar shows LB/RB.
}
