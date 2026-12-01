#include "UI/Screens/SDragonJourneyPage.h"
#include "UI/Widgets/SDragonMenuItem.h"
#include "UI/Widgets/SDragonText.h"
#include "UI/Widgets/SDragonPanel.h"
#include "UI/Widgets/SDragonRule.h"
#include "UI/Widgets/SDragonMeter.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/DragonUISubsystem.h"
#include "UI/DragonUIData.h"
#include "UI/DragonUIFlow.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonInput.h"
#include "DragonIds.h"
#include "DragonFlight.h"
#include "DragonGameInstance.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SWidgetSwitcher.h"
#include "Widgets/Images/SImage.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Framework/Application/SlateApplication.h"
#include "Rendering/SlateRenderTransform.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"

namespace
{
	const FName PageSkyTime(TEXT("skytime"));
	const FName PageDragon(TEXT("dragon"));

	UWorld* JourneyWorld()
	{
		return GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
	}

	UDragonUISubsystem* JourneyUI()
	{
		return UDragonUISubsystem::Get(JourneyWorld());
	}

	FText Str(const TCHAR* Key)
	{
		return FDragonStrings::Get(FName(Key));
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

	int32 ActiveSaga()
	{
		if (UWorld* World = JourneyWorld())
			if (const UDragonGameInstance* GI = Cast<UDragonGameInstance>(World->GetGameInstance()))
				if (GI->GetActiveSaga() > 0) return GI->GetActiveSaga();
		return 0;   // the Slots screen reads 0 as "the most recent saga"
	}

	/** "Last saved 4 min ago" -> "Last saved 4 min ago." so it can lead a sentence in a modal body. */
	FText Sentence(const FText& In)
	{
		FString S = In.ToString().TrimStartAndEnd();
		if (S.IsEmpty()) return FText::GetEmpty();
		if (!S.EndsWith(TEXT(".")) && !S.EndsWith(TEXT("!")) && !S.EndsWith(TEXT("?"))) S += TEXT(".");
		return FText::FromString(S);
	}

	FDragonModalOption Option(const FText& Label, bool bHold, bool bDefault)
	{
		FDragonModalOption O;
		O.Label = Label;
		O.bHoldToConfirm = bHold;
		O.bDefault = bDefault;
		return O;
	}

	TSharedRef<SWidget> Hairline(float Width)
	{
		return SNew(SDragonRule)
			.Width(Width)
			.bHairline(true)
			.bCentredKnot(false)
			.Color(EDragonColor::BronzeDim)
			.Delay(0.08f);
	}
}

void SDragonJourneyPage::Construct(const FArguments& InArgs)
{
	SAssignNew(SkyTime, SDragonSkyTimePage);
	SAssignNew(DragonPage, SDragonDragonPage);

	const float Gap = FDragonUIStyle::Space(EDragonSpace::XL);
	// As tall as its content and centred between the tab rule (y 90) and the footer rule (y 990):
	// round 2, item 13. The page host runs from ~y 114 to ~y 966, so its own centre sits 12 px low;
	// the 24 px bottom pad lifts the block onto the 540 line. (Round 1 top-anchored it at y 200,
	// which left the lower 40 % of the screen empty.)
	ChildSlot
	.HAlign(HAlign_Center)
	.VAlign(VAlign_Center)
	.Padding(0.f, 0.f, 0.f, 24.f)
	[
		SAssignNew(Switcher, SWidgetSwitcher)
		.WidgetIndex(0)
		+ SWidgetSwitcher::Slot()
		[
			// The pause page: the list on the left (520), a hairline, what is going on on the right.
			SNew(SBox)
			.WidthOverride(1240.f)
			[
				SNew(SDragonPanel)
				.Padding(FMargin(48.f, 32.f))
				[
					SNew(SHorizontalBox)
					+ SHorizontalBox::Slot()
					.AutoWidth()
					[
						SNew(SBox)
						.WidthOverride(520.f)
						[
							SAssignNew(List, SVerticalBox)
						]
					]
					+ SHorizontalBox::Slot()
					.AutoWidth()
					.Padding(Gap * 0.5f, 6.f, Gap * 1.5f, 6.f)
					[
						SNew(SBox)
						.WidthOverride(1.f)
						[
							SNew(SImage)
							.Image(FDragonUIStyle::White())
							.ColorAndOpacity(FDragonUIStyle::Color(EDragonColor::Hairline))
						]
					]
					+ SHorizontalBox::Slot()
					.FillWidth(1.f)
					.VAlign(VAlign_Top)
					[
						SAssignNew(Summary, SVerticalBox)
					]
				]
			]
		]
		+ SWidgetSwitcher::Slot()
		[
			SkyTime.ToSharedRef()
		]
		+ SWidgetSwitcher::Slot()
		[
			DragonPage.ToSharedRef()
		]
	];

	UWorld* World = JourneyWorld();
	View = FDragonUIData::Journey(World);
	LastSaved = FDragonUIFlow::LastSavedLine(World);
	Rebuild();
}

int32 SDragonJourneyPage::ItemSignature() const
{
	const bool bSkyTime = View.bOpenSkies && FDragonUIFlow::AreDevKeysAllowed(JourneyWorld());
	return (View.bSaga ? 1 : 0) | (bSkyTime ? 2 : 0) | (View.bSaga && View.bCanRest ? 4 : 0);
}

void SDragonJourneyPage::Rebuild()
{
	ItemSig = ItemSignature();
	List->ClearChildren();
	Items.Reset();

	auto Add = [this](const TCHAR* Key, const TAttribute<FText>& Meta, const TAttribute<FText>& Disabled, TFunction<void()> Do)
	{
		TSharedPtr<SDragonMenuItem> Item;
		List->AddSlot()
		.AutoHeight()
		[
			SAssignNew(Item, SDragonMenuItem)
			.Text(Str(Key))
			.Meta1(Meta)
			.DisabledReason(Disabled)
			.OnClicked(FSimpleDelegate::CreateSPLambda(this, MoveTemp(Do)))
		];
		Items.Add(Item);
	};

	const bool bSaga = View.bSaga;
	const bool bSkyTime = (ItemSig & 2) != 0;
	const bool bRest = (ItemSig & 4) != 0;

	Add(TEXT("ui.journey.resume"), Str(TEXT("ui.journey.resume.meta")), FText::GetEmpty(), []()
	{
		if (UDragonUISubsystem* UI = JourneyUI()) UI->Pop();
	});

	if (bSaga)
	{
		Add(TEXT("ui.journey.save"), Str(TEXT("ui.journey.save.meta")),
			TAttribute<FText>::CreateSPLambda(this, [this]() { return View.bCanSave ? FText::GetEmpty() : View.SaveBlockedWhy; }),
			[this]()
			{
				// Re-ask: the hunt or a scene may have started since the page opened.
				View = FDragonUIData::Journey(JourneyWorld());
				if (!View.bCanSave)
				{
					DragonWidgets::Sound(EUiSfx::Deny);
					UE_LOG(LogDragon, Log, TEXT("[UI] journey: save refused (%s)"), *View.SaveBlockedWhy.ToString());
					return;
				}
				FDragonScreenArgs Args;
				Args.SlotsMode = EDragonSlotsMode::Save;
				Args.Saga = ActiveSaga();
				if (UDragonUISubsystem* UI = JourneyUI()) UI->Push(EDragonScreen::Slots, Args);
			});
	}

	Add(TEXT("ui.journey.load"), Str(TEXT("ui.journey.load.meta")), FText::GetEmpty(), []()
	{
		FDragonScreenArgs Args;
		Args.SlotsMode = EDragonSlotsMode::Load;
		Args.Saga = ActiveSaga();
		if (UDragonUISubsystem* UI = JourneyUI()) UI->Push(EDragonScreen::Slots, Args);
	});

	if (bSaga)
	{
		Add(TEXT("ui.journey.restart"), Str(TEXT("ui.journey.restart.meta")), FText::GetEmpty(), [this]() { AskRestart(); });
	}

	if (bRest)
	{
		// Resting (the dial, the time-lapse, the rest-save) is M3; the item already shows at a lair.
		Add(TEXT("ui.journey.rest"), Str(TEXT("ui.journey.rest.meta")), FText::GetEmpty(), []()
		{
			DragonWidgets::Sound(EUiSfx::Deny);
			UE_LOG(LogDragon, Log, TEXT("[UI] journey: rest is not built yet (M3)"));
		});
	}

	if (bSkyTime)
	{
		Add(TEXT("ui.journey.skytime"), Str(TEXT("ui.journey.skytime.meta")), FText::GetEmpty(), [this]() { OpenSubPage(PageSkyTime); });
	}

	Add(TEXT("ui.journey.dragon"), Str(TEXT("ui.journey.dragon.meta")), FText::GetEmpty(), [this]() { OpenSubPage(PageDragon); });

	Add(TEXT("ui.journey.quit_title"), TAttribute<FText>::CreateSPLambda(this, [this]() { return LastSaved; }), FText::GetEmpty(), [this]() { AskQuit(false); });
	Add(TEXT("ui.journey.quit_desktop"), TAttribute<FText>::CreateSPLambda(this, [this]() { return LastSaved; }), FText::GetEmpty(), [this]() { AskQuit(true); });

	for (int32 i = 0; i < Items.Num(); ++i) Items[i]->PlayEnter(i);
	RebuildSummary();
}

void SDragonJourneyPage::RebuildSummary()
{
	Summary->ClearChildren();
	float Delay = 0.06f;
	const float Step = FDragonUIStyle::Motion(EDragonMotion::Stagger);
	auto Text = [&Delay, Step](const FText& T, EDragonType Type, EDragonColor Color, bool bWrap = false) -> TSharedRef<SWidget>
	{
		const float D = Delay;
		Delay += Step;
		return SNew(SDragonText)
			.Text(T)
			.Type(Type)
			.Color(Color)
			.AutoWrap(bWrap)
			.bRise(true)
			.RiseDelay(D);
	};
	const float S = FDragonUIStyle::Space(EDragonSpace::S);
	const float L = FDragonUIStyle::Space(EDragonSpace::L);

	if (View.bSaga)
	{
		// What is going on now: the chapter, the objective and its sub-line (SYS_UI §4.1).
		if (!View.Eyebrow.IsEmpty())
			Summary->AddSlot().AutoHeight()[ Text(View.Eyebrow, EDragonType::Eyebrow, EDragonColor::Bronze) ];
		Summary->AddSlot().AutoHeight().Padding(0.f, S * 0.5f, 0.f, 0.f)
		[
			Text(View.Line.IsEmpty() ? Str(TEXT("ui.journey.no_objective")) : View.Line, EDragonType::H2, EDragonColor::Frost, true)
		];
		if (!View.Sub.IsEmpty())
			Summary->AddSlot().AutoHeight().Padding(0.f, S * 0.5f, 0.f, 0.f)[ Text(View.Sub, EDragonType::ProseItalic, EDragonColor::Mist, true) ];

		Summary->AddSlot().AutoHeight().Padding(0.f, L, 0.f, L)[ Hairline(180.f) ];

		Summary->AddSlot().AutoHeight()[ Text(Str(TEXT("ui.journey.condition")), EDragonType::Eyebrow, EDragonColor::Bronze) ];
		Summary->AddSlot().AutoHeight().Padding(0.f, S, 0.f, 0.f)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot()
			.AutoWidth()
			.Padding(0.f, 0.f, L * 1.5f, 0.f)
			[
				SNew(SDragonMeter)
				.Label(Str(TEXT("ui.journey.vigour")))
				.Value(View.Condition.Vigour01)
				.Ghost(View.Condition.VigourGhost01 > View.Condition.Vigour01 ? View.Condition.VigourGhost01 : -1.f)
				.Width(200.f)
				.Color(View.Condition.Vigour01 < 0.3f ? EDragonColor::Madder : EDragonColor::Frost)
			]
			+ SHorizontalBox::Slot()
			.AutoWidth()
			[
				SNew(SDragonMeter)
				.Label(Str(TEXT("ui.journey.bind")))
				.Value(View.Condition.Bind01)
				.Width(160.f)   // a 2 px Rope bar like Vigour: ten hairline cells read as debug (round 1, item 20)
				.Color(EDragonColor::Rope)
			]
		];
		if (!View.ConditionNote.IsEmpty())
			Summary->AddSlot().AutoHeight().Padding(0.f, S, 0.f, 0.f)[ Text(View.ConditionNote, EDragonType::Small, EDragonColor::Mist, true) ];

		Summary->AddSlot().AutoHeight().Padding(0.f, L, 0.f, L)[ Hairline(180.f) ];

		Summary->AddSlot().AutoHeight()[ Text(Str(TEXT("ui.journey.this_saga")), EDragonType::Eyebrow, EDragonColor::Bronze) ];
		if (!View.SagaStats.IsEmpty())
			Summary->AddSlot().AutoHeight().Padding(0.f, S * 0.75f, 0.f, 0.f)[ Text(View.SagaStats, EDragonType::Body, EDragonColor::Frost, true) ];
		if (!View.Counts.IsEmpty())
			Summary->AddSlot().AutoHeight().Padding(0.f, S * 0.5f, 0.f, 0.f)[ Text(View.Counts, EDragonType::Small, EDragonColor::Mist, true) ];
		return;
	}

	// Open Skies: where he is, the hour and the sky, and that nothing is being kept.
	FText Place, Gloss, Hour;
	if (const UDragonUISubsystem* UI = JourneyUI())
	{
		const FUiHudFrame& Frame = UI->GetHudFrame();
		Place = Frame.Region.Name;
		if (Frame.Region.bOver || Place.IsEmpty())
		{
			Gloss = Frame.Region.Gloss;
		}
		else
		{
			FFormatNamedArguments Args;
			Args.Add(TEXT("dist"), FDragonUIFormat::Distance(Frame.Region.DistanceKm * 1000.f));
			Args.Add(TEXT("place"), Place);
			Gloss = FDragonStrings::Format(TEXT("ui.journey.distance"), Args);
			Place = Str(TEXT("ui.journey.open_sea"));
		}
		FFormatNamedArguments Args;
		Args.Add(TEXT("time"), FDragonUIFormat::Clock(Frame.Clock.Hours));
		Args.Add(TEXT("weather"), Frame.Clock.Weather);
		Hour = FDragonStrings::Format(TEXT("ui.journey.hour_line"), Args);
	}
	if (Place.IsEmpty()) Place = Str(TEXT("ui.journey.open_sea"));

	Summary->AddSlot().AutoHeight()[ Text(Str(TEXT("ui.journey.open_skies")), EDragonType::Eyebrow, EDragonColor::Bronze) ];
	Summary->AddSlot().AutoHeight().Padding(0.f, S * 0.5f, 0.f, 0.f)[ Text(Place, EDragonType::H2, EDragonColor::Frost, true) ];
	if (!Gloss.IsEmpty())
		Summary->AddSlot().AutoHeight().Padding(0.f, S * 0.5f, 0.f, 0.f)[ Text(Gloss, EDragonType::ProseItalic, EDragonColor::Mist, true) ];
	Summary->AddSlot().AutoHeight().Padding(0.f, L, 0.f, L)[ Hairline(180.f) ];
	Summary->AddSlot().AutoHeight()[ Text(Str(TEXT("ui.journey.the_hour")), EDragonType::Eyebrow, EDragonColor::Bronze) ];
	if (!Hour.IsEmpty())
		Summary->AddSlot().AutoHeight().Padding(0.f, S * 0.75f, 0.f, 0.f)[ Text(Hour, EDragonType::Body, EDragonColor::Frost) ];
	Summary->AddSlot().AutoHeight().Padding(0.f, L, 0.f, L)[ Hairline(180.f) ];
	Summary->AddSlot().AutoHeight()[ Text(Str(TEXT("ui.journey.free_note")), EDragonType::Small, EDragonColor::Faint, true) ];
}

void SDragonJourneyPage::OnShown(FName Page)
{
	UWorld* World = JourneyWorld();
	View = FDragonUIData::Journey(World);
	LastSaved = FDragonUIFlow::LastSavedLine(World);

	// Rebuilding the list would drop the focused item; only do it when the set of items changed.
	if (ItemSignature() != ItemSig)
	{
		Rebuild();
	}
	else
	{
		for (int32 i = 0; i < Items.Num(); ++i) Items[i]->PlayEnter(i);
		RebuildSummary();
	}

	if (Page == PageSkyTime || Page == PageDragon)
	{
		OpenSubPage(Page);
	}
	else if (!SubPage.IsNone())
	{
		// A tab swap away and back shows the list again, the way a fresh visit would.
		SubPage = NAME_None;
		Switcher->SetActiveWidgetIndex(0);
		SubT.Snap(1.f);
		bSubLive = false;
		Switcher->SetRenderOpacity(1.f);
		Switcher->SetRenderTransform(TOptional<FSlateRenderTransform>());
	}
}

TSharedPtr<SWidget> SDragonJourneyPage::GetInitialFocus() const
{
	if (SubPage == PageSkyTime && SkyTime.IsValid()) return SkyTime->GetInitialFocus();
	if (SubPage == PageDragon && DragonPage.IsValid()) return DragonPage->GetInitialFocus();
	if (Items.Num() && Items[0].IsValid()) return Items[0];
	return nullptr;
}

bool SDragonJourneyPage::HandleBack()
{
	// The root (or the screen's RMB) has already played Back.
	if (SubPage.IsNone()) return false;
	CloseSubPage();
	return true;
}

void SDragonJourneyPage::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	Out.Add(BarItem(EDragonAction::MenuAccept, Str(TEXT("ui.hub.select"))));
	if (!SubPage.IsNone()) Out.Add(BarItem(EDragonAction::MenuBack, Str(TEXT("ui.hub.back"))));
}

void SDragonJourneyPage::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	if (SubPage == PageSkyTime && SkyTime.IsValid()) { SkyTime->GetNavTargets(Out); return; }
	if (SubPage == PageDragon && DragonPage.IsValid()) { DragonPage->GetNavTargets(Out); return; }
	for (const TSharedPtr<SDragonMenuItem>& Item : Items)
		if (Item.IsValid()) Out.Add(Item.ToSharedRef());
}

void SDragonJourneyPage::OpenSubPage(FName Page)
{
	// ROADMAP C34: Sky & Time is compiled out of Shipping and never opens in a saga, whichever way
	// it is asked for (the list item, T, the legacy shim), not only where the list hides it.
	if (Page == PageSkyTime && !FDragonUIFlow::AreDevKeysAllowed(JourneyWorld()))
	{
		UE_LOG(LogDragon, Log, TEXT("[UI] journey: Sky & Time is not available here"));
		return;
	}
	const int32 Index = Page == PageSkyTime ? 1 : Page == PageDragon ? 2 : 0;
	if (Index == 0)
	{
		CloseSubPage();
		return;
	}
	if (SubPage.IsNone() && FSlateApplication::IsInitialized())
		ListFocusBeforeSub = FSlateApplication::Get().GetUserFocusedWidget(FSlateApplication::Get().GetUserIndexForKeyboard());

	SubPage = Page;
	Switcher->SetActiveWidgetIndex(Index);
	SubDir = 1;
	SubT.Snap(0.f);
	SubT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
	bSubLive = true;
	FocusUser(GetInitialFocus());
	UE_LOG(LogDragon, Log, TEXT("[UI] journey: %s"), *Page.ToString());
}

void SDragonJourneyPage::CloseSubPage()
{
	if (SubPage.IsNone()) return;
	SubPage = NAME_None;
	Switcher->SetActiveWidgetIndex(0);
	SubDir = -1;
	SubT.Snap(0.f);
	SubT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
	bSubLive = true;
	// Back where the player left the list (the Sky & Time or Dragon item) - only if that was one of
	// this list's items: a sub-page opened straight from flight (T, the legacy shim) remembers
	// whatever had focus before the hub existed, which may be gone or on another screen.
	TSharedPtr<SWidget> Back = ListFocusBeforeSub.Pin();
	if (Back.IsValid() && !Items.ContainsByPredicate([&Back](const TSharedPtr<SDragonMenuItem>& I) { return I.IsValid() && I.Get() == Back.Get(); }))
		Back.Reset();
	FocusUser(Back.IsValid() ? Back : GetInitialFocus());
	ListFocusBeforeSub.Reset();
}

void SDragonJourneyPage::AskRestart()
{
	UDragonUISubsystem* UI = JourneyUI();
	if (!UI) return;
	FDragonModalSpec Spec;
	Spec.Id = TEXT("restart");
	Spec.Title = Str(TEXT("ui.modal.restart.title"));
	Spec.Body = Str(TEXT("ui.modal.restart.body"));
	Spec.Options.Add(Option(Str(TEXT("ui.modal.stay")), false, true));
	Spec.Options.Add(Option(Str(TEXT("ui.modal.restart.confirm")), true, false));
	TWeakObjectPtr<UDragonUISubsystem> WeakUI(UI);
	Spec.OnChoice = [WeakUI](int32 Choice, bool)
	{
		if (Choice != 1) return;
		if (UDragonUISubsystem* Owner = WeakUI.Get())
		{
			UE_LOG(LogDragon, Log, TEXT("[UI] journey: restart from checkpoint"));
			FDragonUIFlow::RestartFromCheckpoint(*Owner);
		}
	};
	UI->ShowModal(Spec);
}

void SDragonJourneyPage::AskQuit(bool bDesktop)
{
	UDragonUISubsystem* UI = JourneyUI();
	if (!UI) return;

	// Say plainly what leaving costs: when the saga was last kept, and whether leaving keeps it now.
	UWorld* World = JourneyWorld();
	View = FDragonUIData::Journey(World);
	LastSaved = FDragonUIFlow::LastSavedLine(World);
	FText Body;
	if (!View.bSaga)
	{
		Body = Str(TEXT("ui.modal.body.open_skies"));
	}
	else
	{
		FFormatNamedArguments Args;
		Args.Add(TEXT("last"), Sentence(LastSaved));
		if (View.bCanSave)
		{
			Body = FDragonStrings::Format(TEXT("ui.modal.body.kept"), Args);
		}
		else
		{
			Args.Add(TEXT("why"), Sentence(View.SaveBlockedWhy));
			Body = FDragonStrings::Format(TEXT("ui.modal.body.lost"), Args);
		}
		Body = FText::FromString(Body.ToString().TrimStartAndEnd());
	}

	FDragonModalSpec Spec;
	Spec.Id = bDesktop ? FName(TEXT("quit_desktop")) : FName(TEXT("quit_title"));
	Spec.Title = Str(bDesktop ? TEXT("ui.modal.quit_desktop.title") : TEXT("ui.modal.quit_title.title"));
	Spec.Body = Body;
	Spec.Options.Add(Option(Str(TEXT("ui.modal.stay")), false, true));
	Spec.Options.Add(Option(Str(bDesktop ? TEXT("ui.modal.quit_desktop.confirm") : TEXT("ui.modal.quit_title.confirm")), true, false));
	TWeakObjectPtr<UDragonUISubsystem> WeakUI(UI);
	Spec.OnChoice = [WeakUI, bDesktop](int32 Choice, bool)
	{
		if (Choice != 1) return;
		UDragonUISubsystem* Owner = WeakUI.Get();
		if (!Owner) return;
		UE_LOG(LogDragon, Log, TEXT("[UI] journey: quit to %s"), bDesktop ? TEXT("desktop") : TEXT("title"));
		if (bDesktop) FDragonUIFlow::QuitToDesktop(*Owner);
		else FDragonUIFlow::QuitToTitle(*Owner);
	};
	UI->ShowModal(Spec);
}

void SDragonJourneyPage::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SDragonHubPage::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	if (!bSubLive || !Switcher.IsValid()) return;

	// Sub-page in and out: crossfade with a 12 px slide (in from the right, back from the left).
	const float T = SubT.Value();
	const float Slide = FDragonUIStyle::IsReducedMotion() ? 0.f : 12.f;
	Switcher->SetRenderOpacity(T);
	Switcher->SetRenderTransform(TOptional<FSlateRenderTransform>(FSlateRenderTransform(FVector2D((1.f - T) * Slide * SubDir, 0.0))));
	if (!SubT.IsRunning())
	{
		bSubLive = false;
		Switcher->SetRenderOpacity(1.f);
		Switcher->SetRenderTransform(TOptional<FSlateRenderTransform>());
	}
}
