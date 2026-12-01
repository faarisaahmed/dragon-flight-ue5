#include "UI/Screens/SDragonHub.h"
#include "UI/Screens/SDragonJourneyPage.h"
#include "UI/Screens/SDragonChartPage.h"
#include "UI/Screens/SDragonSettingsPage.h"
#include "UI/Widgets/SDragonTabBar.h"
#include "UI/Widgets/SDragonActionBar.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUIData.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonPainter.h"
#include "UI/DragonInput.h"
#include "DragonIds.h"
#include "DragonFlight.h"
#include "Widgets/SOverlay.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Framework/Application/SlateApplication.h"
#include "Rendering/SlateRenderTransform.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"

namespace
{
	const TCHAR* GTabIds[] = { TEXT("journey"), TEXT("chart"), TEXT("saga"), TEXT("hoard"), TEXT("folk"), TEXT("wildlife"), TEXT("lore"), TEXT("settings") };
	static_assert(UE_ARRAY_COUNT(GTabIds) == (int32)EDragonHubTab::Count, "one id per hub tab");

	UWorld* HubWorld()
	{
		return GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
	}

	/** The codex tabs need a saga to have anything in them (ROADMAP C31; SYS_UI §4). */
	bool IsSagaOnly(EDragonHubTab Tab)
	{
		return Tab >= EDragonHubTab::Saga && Tab <= EDragonHubTab::Lore;
	}

	FDragonActionBarItem BarItem(EDragonAction Action, const FText& Label, bool bHold = false)
	{
		FDragonActionBarItem Item;
		Item.Action = (uint8)Action;
		Item.Label = Label;
		Item.bHold = bHold;
		return Item;
	}

	void FocusUser(const TSharedPtr<SWidget>& Widget)
	{
		if (!Widget.IsValid() || !FSlateApplication::IsInitialized()) return;
		FSlateApplication::Get().SetUserFocus(FSlateApplication::Get().GetUserIndexForKeyboard(), Widget, EFocusCause::SetDirectly);
	}

	/**
	 * The hub's own depth over the root's even scrim: a deeper band behind the tab row and another
	 * behind the action bar, so the header and the glyphs read on any world without a panel box.
	 */
	class SDragonHubBackdrop : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonHubBackdrop) {}
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			SetCanTick(false);
		}

		virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override { return FVector2D(8.0, 8.0); }

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const FLinearColor Night = FDragonUIStyle::Color(EDragonColor::Night);
			P.RectV(0.f, 0.f, P.W(), 180.f, FDragonPainter::WithA(Night, 0.58f), FDragonPainter::WithA(Night, 0.f));
			P.RectV(0.f, P.H() - 140.f, P.W(), 140.f, FDragonPainter::WithA(Night, 0.f), FDragonPainter::WithA(Night, 0.52f));
			return P.EndLayer();
		}
	};
}

void SDragonHub::Construct(const FArguments& InArgs)
{
	// The mode cannot change while the hub is on the stack (loads and quits reset the stack under a
	// veil), so which tabs exist is decided once here.
	const bool bSaga = FDragonUIData::IsSagaMode(HubWorld());
	TArray<FText> Labels;
	TabVisible.SetNum((int32)EDragonHubTab::Count);
	for (int32 i = 0; i < (int32)EDragonHubTab::Count; ++i)
	{
		Labels.Add(FDragonStrings::Get(FName(*FString::Printf(TEXT("ui.hub.tab.%s"), GTabIds[i]))));
		TabVisible[i] = bSaga || !IsSagaOnly((EDragonHubTab)i);
	}

	const float Gutter = FDragonUIStyle::Space(EDragonSpace::Gutter);
	TSharedRef<SOverlay> Content = SNew(SOverlay)
		+ SOverlay::Slot()
		[
			SNew(SDragonHubBackdrop)
			.Visibility(EVisibility::HitTestInvisible)
		]
		+ SOverlay::Slot()
		.HAlign(HAlign_Center)
		[
			// A 1920 frame with the gutters inside it (content x 96-1824, the same edge as every front-end
			// screen); centred (not stretched) on ultrawide.
			SNew(SBox)
			.WidthOverride(1920.f)
			.Padding(FMargin(Gutter, 44.f, Gutter, 34.f))
			[
				SNew(SVerticalBox)
				+ SVerticalBox::Slot()
				.AutoHeight()
				[
					SAssignNew(Tabs, SDragonTabBar)
					.Tabs(Labels)
					.Visible(TabVisible)
					.Active_Lambda([this]() { return (int32)Active; })
					.Trailing_Lambda([this]() { return HeaderCache; })
					.OnTabClicked_Lambda([this](int32 Index)
					{
						if (Index >= 0 && Index < (int32)EDragonHubTab::Count) ShowTab((EDragonHubTab)Index);
					})
				]
				+ SVerticalBox::Slot()
				.FillHeight(1.f)
				.Padding(0.f, FDragonUIStyle::Space(EDragonSpace::L), 0.f, FDragonUIStyle::Space(EDragonSpace::M))
				[
					SAssignNew(PageHost, SOverlay)
				]
				+ SVerticalBox::Slot()
				.AutoHeight()
				[
					SAssignNew(ActionBar, SDragonActionBar)
					.Items_Lambda([this]()
					{
						TArray<FDragonActionBarItem> Items;
						GetActionBar(Items);
						return Items;
					})
					.OnAction_Lambda([this](EDragonAction Action)
					{
						// A click on "[B] Resume" is the same as pressing Back.
						if (Action == EDragonAction::MenuBack || Action == EDragonAction::Pause)
						{
							if (!HandleBack())
								if (UDragonUISubsystem* UI = GetUI()) UI->Pop();
							return;
						}
						if (Action != EDragonAction::MenuAccept) HandleMenuAction(Action);
					})
				]
			]
		];

	HeaderCache = HeaderText();
	SetScreenContent(Content);
}

EDragonRegister SDragonHub::GetRegister() const
{
	const TSharedPtr<SDragonHubPage> Page = GetPage(Active);
	return Page.IsValid() ? Page->GetRegister() : EDragonRegister::Hall;
}

TSharedPtr<SWidget> SDragonHub::GetInitialFocus() const
{
	if (const TSharedPtr<SDragonHubPage> Page = GetPage(Active))
		if (TSharedPtr<SWidget> Focus = Page->GetInitialFocus()) return Focus;
	// The hub itself takes keys (tabs, Back) when a page has nothing to focus yet.
	return ConstCastSharedRef<SWidget>(AsShared());
}

bool SDragonHub::HandleBack()
{
	// A page with a sub-page open closes it; otherwise Back resumes the game (the subsystem pops us).
	const TSharedPtr<SDragonHubPage> Page = GetPage(Active);
	return Page.IsValid() && Page->HandleBack();
}

bool SDragonHub::HandleMenuAction(EDragonAction Action)
{
	if (Action == EDragonAction::MenuTabPrev || Action == EDragonAction::MenuTabNext)
	{
		const int32 Next = Tabs.IsValid() ? Tabs->NextVisible(Action == EDragonAction::MenuTabNext ? 1 : -1) : -1;
		if (Next >= 0 && Next != (int32)Active) ShowTab((EDragonHubTab)Next);
		return true;
	}
	if (Action == EDragonAction::Chart)
	{
		// Tab/M on the Chart closes it, as the canvas chart did; elsewhere it switches to it.
		if (Active == EDragonHubTab::Chart)
		{
			if (UDragonUISubsystem* UI = GetUI()) UI->Pop();
		}
		else if (IsTabVisible(EDragonHubTab::Chart))
		{
			ShowTab(EDragonHubTab::Chart);
		}
		return true;
	}
	const TSharedPtr<SDragonHubPage> Page = GetPage(Active);
	return Page.IsValid() && Page->HandleMenuAction(Action);
}

void SDragonHub::OnActivated(const FDragonScreenArgs& Args, bool bFirst)
{
	SDragonScreen::OnActivated(Args, bFirst);
	HeaderKey = -1;
	ShowTab(Args.Tab, Args.Page);
}

void SDragonHub::OnUncovered()
{
	// Back from Slots (a save or a cancelled load): Journey refreshes its numbers. Its list is only
	// rebuilt when its items change, so the subsystem can restore the item that had focus.
	if (Active == EDragonHubTab::Journey)
		if (const TSharedPtr<SDragonHubPage> Page = GetPage(Active)) Page->OnShown(NAME_None);
}

void SDragonHub::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	if (const TSharedPtr<SDragonHubPage> Page = GetPage(Active)) Page->GetActionBar(Out);
	const bool bHasBack = Out.ContainsByPredicate([](const FDragonActionBarItem& I) { return I.Action == (uint8)EDragonAction::MenuBack; });
	if (!bHasBack) Out.Add(BarItem(EDragonAction::MenuBack, FDragonStrings::Get(TEXT("ui.hub.resume"))));
}

void SDragonHub::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	if (const TSharedPtr<SDragonHubPage> Page = GetPage(Active)) Page->GetNavTargets(Out);
}

bool SDragonHub::IsAnimating() const
{
	if (SDragonScreen::IsAnimating() || SwapT.IsRunning()) return true;
	const TSharedPtr<SDragonHubPage> Page = GetPage(Active);
	return Page.IsValid() && Page->IsAnimating();
}

void SDragonHub::ShowTab(EDragonHubTab Tab, FName Page)
{
	if (Tab >= EDragonHubTab::Count || !IsTabVisible(Tab))
	{
		if (Tab < EDragonHubTab::Count)
			UE_LOG(LogDragon, Log, TEXT("[UI] hub: tab %s is hidden in Open Skies; showing Journey"), GTabIds[(int32)Tab]);
		Tab = EDragonHubTab::Journey;
	}

	const TSharedPtr<SDragonHubPage> NewPage = EnsurePage(Tab);
	if (!NewPage.IsValid()) return;

	const bool bChange = !bEverShown || Tab != Active;
	if (bChange)
	{
		if (bEverShown)
			if (const TSharedPtr<SDragonHubPage> Old = GetPage(Active)) Old->OnHidden();

		Previous = bEverShown ? Active : Tab;
		Active = Tab;
		SwapDir = (int32)Active >= (int32)Previous ? 1 : -1;
		if (bEverShown)
		{
			// Crossfade with a 12 px slide in the direction of travel (SYS_UI §1.5 Panel).
			SwapT.Snap(0.f);
			SwapT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
			bSwapLive = true;
		}
		else
		{
			// The first page rides the screen's own entrance; a second motion on top would be noise.
			SwapT.Snap(1.f);
		}
		ApplySwap();

		// The chart unrolls (vellum); every other tab is a page turn. Opening the hub on Journey is
		// already announced by the screen push, so it stays silent.
		if (Tab == EDragonHubTab::Chart) DragonWidgets::Sound(EUiSfx::MapOpen);
		else if (bEverShown) DragonWidgets::Sound(EUiSfx::Tab);

		bEverShown = true;
		UE_LOG(LogDragon, Log, TEXT("[UI] hub: tab %s%s%s"), GTabIds[(int32)Tab], Page.IsNone() ? TEXT("") : TEXT(" > "), Page.IsNone() ? TEXT("") : *Page.ToString());
	}

	NewPage->OnShown(Page);
	FocusUser(NewPage->GetInitialFocus());
}

TSharedPtr<SDragonHubPage> SDragonHub::GetPage(EDragonHubTab Tab) const
{
	const TSharedPtr<SDragonHubPage>* Found = Pages.Find(Tab);
	return Found ? *Found : TSharedPtr<SDragonHubPage>();
}

bool SDragonHub::IsTabVisible(EDragonHubTab Tab) const
{
	const int32 Index = (int32)Tab;
	return TabVisible.IsValidIndex(Index) && TabVisible[Index];
}

TSharedPtr<SDragonHubPage> SDragonHub::EnsurePage(EDragonHubTab Tab)
{
	if (const TSharedPtr<SDragonHubPage>* Found = Pages.Find(Tab)) return *Found;
	if (!PageHost.IsValid()) return nullptr;

	// Pages are built on first show and then live as long as the hub (their state survives tab swaps).
	TSharedPtr<SDragonHubPage> Page;
	switch (Tab)
	{
	case EDragonHubTab::Journey: Page = SNew(SDragonJourneyPage); break;
	case EDragonHubTab::Chart: Page = SNew(SDragonChartPage); break;
	case EDragonHubTab::Settings: Page = SNew(SDragonSettingsPage); break;
	case EDragonHubTab::Saga:
	case EDragonHubTab::Hoard:
	case EDragonHubTab::Folk:
	case EDragonHubTab::Wildlife:
	case EDragonHubTab::Lore: Page = SNew(SDragonCodexPage).Tab(Tab); break;
	default: return nullptr;
	}

	TSharedRef<SBox> Host = SNew(SBox)
		.Visibility(EVisibility::Collapsed)
		[
			Page.ToSharedRef()
		];
	PageHost->AddSlot()
	[
		Host
	];
	Pages.Add(Tab, Page);
	Hosts.Add(Tab, Host);
	return Page;
}

FText SDragonHub::HeaderText() const
{
	const UDragonUISubsystem* UI = GetUI();
	if (!UI) return FText::GetEmpty();
	// The HUD frame is built every tick (also paused, also under -UiFake): one source for the clock.
	const FUiClockView& Clock = UI->GetHudFrame().Clock;
	FFormatNamedArguments Args;
	Args.Add(TEXT("time"), FDragonUIFormat::Clock(Clock.Hours));
	if (Clock.bSaga)
	{
		Args.Add(TEXT("day"), FDragonUIFormat::Day(Clock.Day));
		return FDragonStrings::Format(TEXT("ui.hub.header.saga"), Args);
	}
	Args.Add(TEXT("weather"), Clock.Weather);
	return FDragonStrings::Format(TEXT("ui.hub.header.free"), Args);
}

void SDragonHub::ApplySwap()
{
	const float T = SwapT.Value();
	const float Slide = FDragonUIStyle::IsReducedMotion() ? 0.f : 12.f;
	for (const TPair<EDragonHubTab, TSharedPtr<SWidget>>& It : Hosts)
	{
		if (!It.Value.IsValid()) continue;
		SWidget& Host = *It.Value;
		if (It.Key == Active)
		{
			Host.SetVisibility(EVisibility::SelfHitTestInvisible);
			Host.SetRenderOpacity(T);
			Host.SetRenderTransform(TOptional<FSlateRenderTransform>(FSlateRenderTransform(FVector2D((1.f - T) * Slide * SwapDir, 0.0))));
		}
		else if (It.Key == Previous && T < 1.f)
		{
			// The old page leaves the other way, and can no longer be clicked while it fades.
			Host.SetVisibility(EVisibility::HitTestInvisible);
			Host.SetRenderOpacity(1.f - T);
			Host.SetRenderTransform(TOptional<FSlateRenderTransform>(FSlateRenderTransform(FVector2D(-T * Slide * SwapDir, 0.0))));
		}
		else
		{
			Host.SetVisibility(EVisibility::Collapsed);
		}
	}
	if (!SwapT.IsRunning()) bSwapLive = false;
}

void SDragonHub::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SDragonScreen::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);

	if (bSwapLive) ApplySwap();

	// The header changes once a minute of game time at most: format it only then (and once a second
	// for the weather word in Open Skies), not every frame.
	const double Now = DragonUINow();
	if (const UDragonUISubsystem* UI = GetUI())
	{
		const FUiClockView& Clock = UI->GetHudFrame().Clock;
		const int32 Key = (int32)(FMath::Clamp(Clock.Hours, 0.f, 24.f) * 60.f) + (int32)(Clock.Day % 100000) * 1440;
		if (Key != HeaderKey || Now - HeaderAt > 1.0)
		{
			HeaderKey = Key;
			HeaderAt = Now;
			HeaderCache = HeaderText();
		}
	}
}
