#include "UI/Screens/SDragonNewSaga.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIData.h"
#include "UI/DragonUIFake.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonActionBar.h"
#include "UI/Widgets/SDragonButton.h"
#include "UI/Widgets/SDragonMenuItem.h"
#include "UI/Widgets/SDragonMeter.h"
#include "UI/Widgets/SDragonPanel.h"
#include "UI/Widgets/SDragonRule.h"
#include "UI/Widgets/SDragonSlider.h"
#include "UI/Widgets/SDragonStepper.h"
#include "UI/Widgets/SDragonText.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "Framework/Application/SlateApplication.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SOverlay.h"
#include "Widgets/Layout/SBorder.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/Layout/SSpacer.h"

// Four steps on one screen. Each step is two panes: the options (a short list of menu items) and
// the details of the option under focus, so the player reads what a choice means before making
// it. Step 3 has no details panel at all: the real HUD plays over the flyover at the mode in focus.

namespace
{
	FText Str(const TCHAR* Key) { return FDragonStrings::Get(FName(Key)); }

	const TCHAR* HuntKeys[] = { TEXT("gentle"), TEXT("watchful"), TEXT("relentless"), TEXT("custom") };
	const TCHAR* GuidanceKeys[] = { TEXT("marked"), TEXT("told") };
	const TCHAR* DisplayKeys[] = { TEXT("contextual"), TEXT("full"), TEXT("minimal") };
	const TCHAR* MeterKeys[] = { TEXT("sight"), TEXT("aim"), TEXT("grip"), TEXT("pursuit") };

	FText KeyText(const TCHAR* Area, const TCHAR* Name, const TCHAR* Suffix = nullptr)
	{
		const FString Key = Suffix ? FString::Printf(TEXT("ui.newsaga.%s.%s.%s"), Area, Name, Suffix) : FString::Printf(TEXT("ui.newsaga.%s.%s"), Area, Name);
		return FDragonStrings::Get(FName(*Key));
	}

	// Sized to the content, on the 96 px gutters (round 1, item 5): a 480 list as tall as its options
	// (min 320), the detail pane from there to x 1824 (the stepper's right edge), as tall as its words.
	constexpr float OptionsW = 480.f;
	constexpr float OptionsMinH = 360.f;   // both panes share it, so their bottoms align (round 2, item 14)
	constexpr float MeterLabelW = 96.f;    // the meters' label column: every bar starts on one line
	// Step 3 (round 2, item 1): the options sit low on the left, ending above the HUD's instrument
	// cluster (y 886-1036 at x 64-280), and the words sit beside them in the bottom band.
	constexpr float PreviewBottom = 220.f; // 1080 - 860
	constexpr float PreviewMinH = 300.f;
	constexpr float PreviewBandH = 440.f;  // the scrim band: 0 -> 0.70 over 260 px, then held
	constexpr float ProseWrap = 780.f;   // ~90 characters of 21 px Garamond
}

void SDragonNewSaga::Construct(const FArguments& InArgs)
{
	SwapT.Snap(1.f);
	HeaderT.Snap(1.f);
	TArray<FText> StepNames = { Str(TEXT("ui.newsaga.step.hunt")), Str(TEXT("ui.newsaga.step.guidance")), Str(TEXT("ui.newsaga.step.display")), Str(TEXT("ui.newsaga.step.begin")) };

	SetScreenContent(
		SNew(SOverlay)
		// Header: the screen title and its rule, left.
		+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Top).Padding(FMargin(96.f, 88.f, 0.f, 0.f))
		[
			SNew(SBorder)
			.BorderImage(FDragonUIStyle::None())
			.Padding(0.f)
			.ColorAndOpacity(this, &SDragonNewSaga::GetHeaderTint)
			[
				SNew(SVerticalBox)
				+ SVerticalBox::Slot().AutoHeight()
				[
					SNew(SDragonText).Text(Str(TEXT("ui.newsaga.title"))).Type(EDragonType::H1).Color(EDragonColor::Frost).bRise(true)
				]
				+ SVerticalBox::Slot().AutoHeight().HAlign(HAlign_Left).Padding(FMargin(0.f, 10.f, 0.f, 0.f))
				[
					SNew(SDragonRule).Width(DragonWidgets::HeaderRuleWidth(Str(TEXT("ui.newsaga.title")))).bHairline(true).bCentredKnot(false).Delay(0.12f)
				]
			]
		]
		// The stepper, right, on the title's line.
		+ SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Top).Padding(FMargin(0.f, 104.f, 96.f, 0.f))
		[
			SNew(SBorder)
			.BorderImage(FDragonUIStyle::None())
			.Padding(0.f)
			.ColorAndOpacity(this, &SDragonNewSaga::GetHeaderTint)
			.Visibility_Lambda([this]() { return HeaderT.Value() > 0.01f ? EVisibility::Visible : EVisibility::Hidden; })
			[
				SAssignNew(Stepper, SDragonStepper)
				.Steps(StepNames)
				.Current_Lambda([this]() { return Step - 1; })
				.OnStepClicked_Lambda([this](int32 Index)
				{
					// Only steps already passed can be clicked back to.
					if (Index + 1 < Step) GoToStep(Index + 1, -1);
				})
			]
		]
		// The two panes (steps 1, 2 and 4).
		+ SOverlay::Slot().HAlign(HAlign_Fill).VAlign(VAlign_Top).Padding(FMargin(96.f, 236.f, 96.f, 0.f))
		[
			SNew(SBorder)
			.Visibility_Lambda([this]() { return Step == 3 ? EVisibility::Collapsed : EVisibility::SelfHitTestInvisible; })
			.BorderImage(FDragonUIStyle::None())
			.Padding(0.f)
			.ColorAndOpacity(this, &SDragonNewSaga::GetPaneTint)
			.RenderTransform(this, &SDragonNewSaga::GetPaneTransform)
			[
				SNew(SHorizontalBox)
				+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Top)
				[
					SNew(SBox).WidthOverride(OptionsW).MinDesiredHeight(OptionsMinH)
					[
						SNew(SDragonPanel).Padding(FMargin(28.f, 30.f))
						[
							SAssignNew(Options, SVerticalBox)
						]
					]
				]
				+ SHorizontalBox::Slot().FillWidth(1.f).VAlign(VAlign_Top).Padding(FMargin(48.f, 0.f, 0.f, 0.f))
				[
					SNew(SBox).MinDesiredHeight(OptionsMinH)
					[
						SNew(SDragonPanel)
						.Padding(FMargin(40.f, 40.f))
						[
							SAssignNew(Details, SVerticalBox)
						]
					]
				]
			]
		]
		// Step 3: the options low on the left, over the bottom band.
		+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Bottom).Padding(FMargin(96.f, 0.f, 0.f, PreviewBottom))
		[
			SNew(SBorder)
			.Visibility_Lambda([this]() { return Step == 3 ? EVisibility::SelfHitTestInvisible : EVisibility::Collapsed; })
			.BorderImage(FDragonUIStyle::None())
			.Padding(0.f)
			.ColorAndOpacity(this, &SDragonNewSaga::GetPaneTint)
			.RenderTransform(this, &SDragonNewSaga::GetPaneTransform)
			[
				SNew(SBox).WidthOverride(OptionsW).MinDesiredHeight(PreviewMinH)
				[
					SNew(SDragonPanel).Padding(FMargin(28.f, 30.f))
					[
						SAssignNew(Options3, SVerticalBox)
					]
				]
			]
		]
		// Step 3: what the focused mode means, in the band beside the options, bottoms aligned.
		+ SOverlay::Slot().HAlign(HAlign_Left).VAlign(VAlign_Bottom).Padding(FMargin(96.f + OptionsW + 48.f, 0.f, 96.f, PreviewBottom))
		[
			SNew(SBorder)
			.Visibility_Lambda([this]() { return Step == 3 ? EVisibility::SelfHitTestInvisible : EVisibility::Collapsed; })
			.BorderImage(FDragonUIStyle::None())
			.Padding(0.f)
			.ColorAndOpacity(this, &SDragonNewSaga::GetPaneTint)
			.RenderTransform(this, &SDragonNewSaga::GetPaneTransform)
			[
				SNew(SBox).MaxDesiredWidth(ProseWrap)
				[
					SAssignNew(Details3, SVerticalBox)
				]
			]
		]
		// Step 3: where the player is, now that the stepper has made way for the HUD.
		+ SOverlay::Slot().HAlign(HAlign_Right).VAlign(VAlign_Bottom).Padding(FMargin(0.f, 0.f, 96.f, 96.f))
		[
			SNew(SBorder)
			.Visibility_Lambda([this]() { return Step == 3 ? EVisibility::HitTestInvisible : EVisibility::Collapsed; })
			.BorderImage(FDragonUIStyle::None())
			.Padding(0.f)
			.ColorAndOpacity(this, &SDragonNewSaga::GetPaneTint)
			[
				SNew(SDragonText)
				.Text_Lambda([this]()
				{
					FFormatNamedArguments A;
					A.Add(TEXT("n"), FText::AsNumber(Step));
					A.Add(TEXT("total"), FText::AsNumber(4));
					A.Add(TEXT("step"), Str(TEXT("ui.newsaga.step.display")));
					return FDragonStrings::Format(TEXT("ui.newsaga.step.count"), A);
				})
				.Type(EDragonType::Eyebrow)
				.Color(EDragonColor::Bronze)
			]
		]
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
				if (Action == EDragonAction::MenuBack && !HandleBack())
				{
					if (UDragonUISubsystem* UI = GetUI()) UI->Pop();
				}
				else if (Action != EDragonAction::MenuBack)
				{
					HandleMenuAction(Action);
				}
			})
		]);
}

// ------------------------------------------------------------------------------------------------
// Options
// ------------------------------------------------------------------------------------------------

int32 SDragonNewSaga::OptionCount(int32 InStep) const
{
	return InStep == 1 ? 4 : InStep == 2 ? 2 : InStep == 3 ? 3 : 0;
}

int32 SDragonNewSaga::ChosenIndex(int32 InStep) const
{
	switch (InStep)
	{
	case 1: return (int32)Choices.Difficulty;
	case 2: return (int32)Choices.Guidance;
	case 3: return FMath::Min((int32)Choices.HudMode, 2);
	default: return 0;
	}
}

FText SDragonNewSaga::OptionName(int32 InStep, int32 Index) const
{
	switch (InStep)
	{
	case 1: return KeyText(TEXT("hunt"), HuntKeys[FMath::Clamp(Index, 0, 3)]);
	case 2: return KeyText(TEXT("guidance"), GuidanceKeys[FMath::Clamp(Index, 0, 1)]);
	case 3: return KeyText(TEXT("display"), DisplayKeys[FMath::Clamp(Index, 0, 2)]);
	default: return FText::GetEmpty();
	}
}

FText SDragonNewSaga::OptionDesc(int32 InStep, int32 Index) const
{
	switch (InStep)
	{
	case 1: return KeyText(TEXT("hunt"), HuntKeys[FMath::Clamp(Index, 0, 3)], TEXT("desc"));
	case 2: return KeyText(TEXT("guidance"), GuidanceKeys[FMath::Clamp(Index, 0, 1)], TEXT("desc"));
	case 3: return KeyText(TEXT("display"), DisplayKeys[FMath::Clamp(Index, 0, 2)], TEXT("desc"));
	default: return FText::GetEmpty();
	}
}

float SDragonNewSaga::MeterValue(int32 Meter) const
{
	// The presets' multipliers come from the settings (one table for the game and this preview);
	// Custom shows the sliders' own values. 0.5x..1.5x fills 0..7 cells.
	float Mul = 1.f;
	if (PreviewIndex == (int32)EDragonDifficulty::Custom)
	{
		Mul = Choices.Custom[FMath::Clamp(Meter, 0, 3)];
	}
	else
	{
		FDragonUISettings T = FDragonUISettings::Defaults();
		T.Difficulty = (EDragonDifficulty)FMath::Clamp(PreviewIndex, 0, 2);
		Mul = T.HuntMultiplier(Meter);
	}
	return FMath::Clamp((Mul - 0.5f) / 1.f, 0.f, 1.f);
}

void SDragonNewSaga::BuildStep(int32 InStep)
{
	Options->ClearChildren();
	Details->ClearChildren();
	Options3->ClearChildren();
	Details3->ClearChildren();
	// Step 3 builds into its own (bottom) layout; the code below is the same for every step.
	SVerticalBox& Opts = InStep == 3 ? *Options3 : *Options;
	SVerticalBox& Dets = InStep == 3 ? *Details3 : *Details;
	OptionWidgets.Reset();
	BeginButton.Reset();
	PreviewIndex = ChosenIndex(InStep);
	TWeakPtr<SDragonNewSaga> Weak = SharedThis(this);

	// --- options -------------------------------------------------------------------------------
	if (InStep <= 3)
	{
		Opts.AddSlot().AutoHeight().Padding(FMargin(0.f, 0.f, 0.f, 14.f))
		[
			SNew(SDragonText).Text(Str(*FString::Printf(TEXT("ui.newsaga.ask.%d"), InStep))).Type(EDragonType::Eyebrow).Color(EDragonColor::Bronze).bRise(true)
		];
		for (int32 i = 0; i < OptionCount(InStep); ++i)
		{
			// The game's own defaults are marked, so a first-time player has a safe answer.
			const bool bDefault = (InStep == 1 && i == (int32)EDragonDifficulty::Watchful) || (InStep == 2 && i == 0) || (InStep == 3 && i == 0);
			TSharedPtr<SDragonMenuItem> Item;
			Opts.AddSlot().AutoHeight()
			[
				SAssignNew(Item, SDragonMenuItem)
				.Text(OptionName(InStep, i))
				.Meta1(bDefault ? Str(TEXT("ui.newsaga.default")) : FText::GetEmpty())
				.OnFocused_Lambda([Weak, i]() { if (TSharedPtr<SDragonNewSaga> S = Weak.Pin()) S->SetPreview(i); })
				.OnClicked_Lambda([Weak, i]() { if (TSharedPtr<SDragonNewSaga> S = Weak.Pin()) S->Choose(i); })
			];
			Item->PlayEnter(i);
			OptionWidgets.Add(Item);
		}
	}
	else
	{
		// Step 4: the three answers (each a way back to its step) and Begin.
		Opts.AddSlot().AutoHeight().Padding(FMargin(0.f, 0.f, 0.f, 14.f))
		[
			SNew(SDragonText).Text(Str(TEXT("ui.newsaga.ask.4"))).Type(EDragonType::Eyebrow).Color(EDragonColor::Bronze).bRise(true)
		];
		for (int32 s = 1; s <= 3; ++s)
		{
			// Label and value (Small Mist / BodyStrong Frost): a record of the choice, not one more
			// menu entry in caps (round 2, item 14). Still focusable: each leads back to its step.
			const FText StepName = Str(*FString::Printf(TEXT("ui.newsaga.step.%s"), s == 1 ? TEXT("hunt") : s == 2 ? TEXT("guidance") : TEXT("display")));
			TSharedPtr<SDragonMenuItem> Item;
			Opts.AddSlot().AutoHeight()
			[
				SAssignNew(Item, SDragonMenuItem)
				.Label(StepName)
				.Text(OptionName(s, ChosenIndex(s)))
				.Meta1(Str(TEXT("ui.newsaga.summary.change")))
				.OnClicked_Lambda([Weak, s]() { if (TSharedPtr<SDragonNewSaga> S = Weak.Pin()) S->GoToStep(s, -1); })
			];
			Item->PlayEnter(s - 1);
			OptionWidgets.Add(Item);
		}
		TSharedPtr<SDragonButton> Btn;
		// Begin's words start on the list's text edge (x 154: the items' 30 px inset = the button's 28 + 2).
		Opts.AddSlot().AutoHeight().HAlign(HAlign_Left).Padding(FMargin(2.f, 30.f, 0.f, 0.f))
		[
			// No MinWidth: a menu-like label centred in a 320 box sat off the list's text edge.
			SAssignNew(Btn, SDragonButton)
			.Text(Str(TEXT("ui.newsaga.begin")))
			.Style(EDragonButtonStyle::Primary)
			.Height(56.f)
			.OnClicked_Lambda([Weak]() { if (TSharedPtr<SDragonNewSaga> S = Weak.Pin()) S->Begin(); })
		];
		BeginButton = Btn;
		OptionWidgets.Add(Btn);
	}

	// --- details -------------------------------------------------------------------------------
	auto Heading = [this, InStep]() { return InStep <= 3 ? OptionName(InStep, PreviewIndex) : Str(TEXT("ui.newsaga.summary.title")); };
	Dets.AddSlot().AutoHeight()
	[
		SNew(SDragonText).Text_Lambda(Heading).Type(EDragonType::H2).Color(EDragonColor::Frost).bRise(true)
	];
	Dets.AddSlot().AutoHeight().HAlign(HAlign_Left).Padding(FMargin(0.f, 12.f, 0.f, 18.f))
	[
		SNew(SDragonRule).Width(360.f).bHairline(true).bCentredKnot(false).Delay(0.1f)
	];

	if (InStep <= 3)
	{
		Dets.AddSlot().AutoHeight().HAlign(HAlign_Left)   // left: in a Fill slot the cap never applied (a 1100 px measure)
		[
			SNew(SBox).MaxDesiredWidth(ProseWrap)
			[
				SNew(SDragonText)
				.Text_Lambda([this, InStep]() { return OptionDesc(InStep, PreviewIndex); })
				.Type(EDragonType::Prose)
				.Color(EDragonColor::Frost)
				.AutoWrap(true)
				.bRise(true)
				.RiseDelay(0.08f)
			]
		];
	}

	if (InStep == 1)
	{
		// The four hunt multipliers as segment meters (or, for Custom, as sliders).
		TSharedPtr<SVerticalBox> Grid = SNew(SVerticalBox);
		for (int32 Row = 0; Row < 2; ++Row)
		{
			TSharedPtr<SHorizontalBox> Line = SNew(SHorizontalBox);
			for (int32 Col = 0; Col < 2; ++Col)
			{
				const int32 M = Row * 2 + Col;
				Line->AddSlot().AutoWidth().Padding(FMargin(0.f, 0.f, 40.f, 0.f))
				[
					SNew(SDragonMeter)
					.Label(KeyText(TEXT("meter"), MeterKeys[M]))
					.Value_Lambda([this, M]() { return MeterValue(M); })
					.Width(260.f)   // a 2 px bar like Vigour: hairline cells read as debug (round 1, item 20)
					.LabelW(MeterLabelW)
					.Color(EDragonColor::Frost)
				];
			}
			Grid->AddSlot().AutoHeight().Padding(FMargin(0.f, 0.f, 0.f, 14.f))[Line.ToSharedRef()];
		}
		Dets.AddSlot().AutoHeight().Padding(FMargin(0.f, 28.f, 0.f, 0.f))
		[
			SNew(SBox).Visibility_Lambda([this]() { return PreviewIndex == (int32)EDragonDifficulty::Custom ? EVisibility::Collapsed : EVisibility::Visible; })
			[
				Grid.ToSharedRef()
			]
		];

		TSharedPtr<SVerticalBox> Sliders = SNew(SVerticalBox);
		for (int32 M = 0; M < 4; ++M)
		{
			TSharedPtr<SDragonSlider> Slider;
			Sliders->AddSlot().AutoHeight().Padding(FMargin(0.f, 0.f, 0.f, 10.f))
			[
				SNew(SHorizontalBox)
				+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
				[
					SNew(SBox).WidthOverride(140.f)
					[
						SNew(SDragonText).Text(KeyText(TEXT("meter"), MeterKeys[M])).Type(EDragonType::Body).Color(EDragonColor::Mist)
					]
				]
				+ SHorizontalBox::Slot().AutoWidth().VAlign(VAlign_Center)
				[
					SAssignNew(Slider, SDragonSlider)
					.Value_Lambda([this, M]() { return Choices.Custom[M]; })
					.Min(0.5f)
					.Max(1.5f)
					.Step(0.05f)
					.Width(360.f)
					.Format_Lambda([](float V) { return FText::FromString(FString::Printf(TEXT("%.2fx"), V)); })
					.OnChanged_Lambda([this, M](float V) { Choices.Custom[M] = FMath::Clamp(V, 0.5f, 1.5f); })
				]
			];
			OptionWidgets.Add(Slider);
		}
		Dets.AddSlot().AutoHeight().Padding(FMargin(0.f, 24.f, 0.f, 0.f))
		[
			SNew(SBox).Visibility_Lambda([this]() { return PreviewIndex == (int32)EDragonDifficulty::Custom ? EVisibility::Visible : EVisibility::Collapsed; })
			[
				Sliders.ToSharedRef()
			]
		];
	}
	else if (InStep == 2)
	{
		Dets.AddSlot().AutoHeight().Padding(FMargin(0.f, 24.f, 0.f, 0.f))
		[
			SNew(SDragonText).Text_Lambda([this]() { return KeyText(TEXT("guidance"), GuidanceKeys[FMath::Clamp(PreviewIndex, 0, 1)], TEXT("shows")); })
			.Type(EDragonType::Small).Color(EDragonColor::Mist).AutoWrap(true)
		];
	}
	else if (InStep == 3)
	{
		Dets.AddSlot().AutoHeight().Padding(FMargin(0.f, 24.f, 0.f, 0.f))
		[
			SNew(SDragonText).Text(Str(TEXT("ui.newsaga.preview.note"))).Type(EDragonType::Small).Color(EDragonColor::Mist).AutoWrap(true)
		];
	}
	else
	{
		// Begin: where the saga starts and which saga it goes into.
		const int32 Free = Choices.Saga > 0 ? Choices.Saga : FDragonUIData::FirstFreeSaga();
		FText SagaLine;
		if (Free > 0)
		{
			FFormatNamedArguments A;
			A.Add(TEXT("saga"), FDragonUIFormat::Roman(Free));
			SagaLine = FDragonStrings::Format(TEXT("ui.newsaga.saga_free"), A);
		}
		else
		{
			SagaLine = Str(TEXT("ui.newsaga.saga_full"));
		}
		Dets.AddSlot().AutoHeight().HAlign(HAlign_Left)   // left: in a Fill slot the cap never applied (a 1100 px measure)
		[
			SNew(SBox).MaxDesiredWidth(ProseWrap)
			[
				SNew(SDragonText).Text(Str(TEXT("ui.newsaga.opening"))).Type(EDragonType::ProseItalic).Color(EDragonColor::Frost).AutoWrap(true).bRise(true).RiseDelay(0.08f)
			]
		];
		Dets.AddSlot().AutoHeight().Padding(FMargin(0.f, 26.f, 0.f, 0.f))
		[
			SNew(SDragonText).Text(SagaLine).Type(EDragonType::Body).Color(Free > 0 ? EDragonColor::Mist : EDragonColor::Amber).AutoWrap(true).bRise(true).RiseDelay(0.16f)
		];
	}

	Dets.AddSlot().FillHeight(1.f)[SNew(SSpacer)];
	if (InStep <= 2)
	{
		Dets.AddSlot().AutoHeight().Padding(FMargin(0.f, 24.f, 0.f, 0.f))
		[
			SNew(SDragonText).Text(Str(TEXT("ui.newsaga.later"))).Type(EDragonType::Small).Color(EDragonColor::Faint)
		];
	}
}

void SDragonNewSaga::SetPreview(int32 Index)
{
	PreviewIndex = Index;
	// The HUD behind the screen follows the focused mode, so the preview is the real thing.
	if (Step == 3 && bPreviewing)
	{
		const EDragonHudMode Mode = (EDragonHudMode)FMath::Clamp(Index, 0, 2);
		if (FDragonUISettings::Get().HudMode != Mode) FDragonUISettings::Edit(EDragonSettingsGroup::Hud, [Mode](FDragonUISettings& S) { S.HudMode = Mode; });
	}
}

void SDragonNewSaga::Choose(int32 Index)
{
	switch (Step)
	{
	case 1: Choices.Difficulty = (EDragonDifficulty)FMath::Clamp(Index, 0, 3); break;
	case 2: Choices.Guidance = (EDragonGuidance)FMath::Clamp(Index, 0, 1); break;
	case 3: Choices.HudMode = (EDragonHudMode)FMath::Clamp(Index, 0, 2); break;
	default: break;
	}
	// Custom asks for its numbers first: Accept on it moves focus into the sliders instead.
	if (Step == 1 && Index == (int32)EDragonDifficulty::Custom && OptionWidgets.Num() > 4 && OptionWidgets[4].IsValid() && FSlateApplication::IsInitialized())
	{
		const bool bInSliders = OptionWidgets.IndexOfByPredicate([](const TSharedPtr<SWidget>& W) { return W.IsValid() && DragonWidgets::HasUserFocus(*W); }) >= 4;
		if (!bInSliders)
		{
			FSlateApplication::Get().SetUserFocus(0, OptionWidgets[4], EFocusCause::Navigation);
			return;
		}
	}
	GoToStep(Step + 1, 1);
}

void SDragonNewSaga::GoToStep(int32 InStep, int32 Dir)
{
	InStep = FMath::Clamp(InStep, 1, 4);
	if (InStep == Step && OptionWidgets.Num() > 0) return;
	if (Step == 3 && InStep != 3) LeavePreview();
	Step = InStep;
	SwapDir = Dir >= 0 ? 1 : -1;
	BuildStep(Step);
	SwapT.Snap(0.f);
	SwapT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel));
	// The header and stepper leave for the HUD preview and come back after it (Panel).
	const bool bHeader = Step != 3;
	if (bHeader && HeaderT.To < 0.5f) HeaderT.Play(FDragonUIStyle::Motion(EDragonMotion::Panel), false);
	else if (!bHeader && HeaderT.To > 0.5f) HeaderT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Panel), false);
	DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Panel));
	DragonWidgets::Sound(EUiSfx::Tab);
	if (Step == 3) EnterPreview();
	FocusInitial();
}

void SDragonNewSaga::FocusInitial()
{
	const TSharedPtr<SWidget> Want = GetInitialFocus();
	if (Want.IsValid() && FSlateApplication::IsInitialized()) FSlateApplication::Get().SetUserFocus(0, Want, EFocusCause::Navigation);
}

void SDragonNewSaga::EnterPreview()
{
	if (bPreviewing) return;
	bPreviewing = true;
	SavedHudMode = FDragonUISettings::Get().HudMode;
	bSavedFakeOn = FDragonUIFake::IsOn();
	SavedScene = FDragonUIFake::GetScene();
	// A sample objective gives the HUD something to show over the flyover (FDragonUIFake: never
	// shipped; in Shipping the preview is the calm HUD alone).
	FDragonUIFake::SetOn(true);
	FDragonUIFake::SetScene(EUiFakeScene::Objective);
	SetPreview(PreviewIndex);
}

void SDragonNewSaga::LeavePreview()
{
	if (!bPreviewing) return;
	bPreviewing = false;
	FDragonUIFake::SetScene(SavedScene);
	FDragonUIFake::SetOn(bSavedFakeOn);
	// The previewed mode was only a preview: the chosen one is applied by Begin.
	if (FDragonUISettings::Get().HudMode != SavedHudMode)
	{
		const EDragonHudMode Mode = SavedHudMode;
		FDragonUISettings::Edit(EDragonSettingsGroup::Hud, [Mode](FDragonUISettings& S) { S.HudMode = Mode; });
	}
}

void SDragonNewSaga::Begin()
{
	UDragonUISubsystem* UI = GetUI();
	if (!UI) return;
	LeavePreview();
	if (Choices.Saga <= 0)
	{
		const int32 Free = FDragonUIData::FirstFreeSaga();
		if (Free <= 0)
		{
			// Every saga holds a journey: Slots asks which to give up, then calls OnSagaChosen.
			FDragonScreenArgs A;
			A.SlotsMode = EDragonSlotsMode::NewSaga;
			A.bFromFrontEnd = ScreenArgs.bFromFrontEnd;
			UI->Push(EDragonScreen::Slots, A);
			return;
		}
		Choices.Saga = Free;
	}
	DragonWidgets::Sound(EUiSfx::Accept);
	FDragonUIFlow::NewSaga(*UI, Choices);
}

void SDragonNewSaga::OnSagaChosen(int32 Saga)
{
	Choices.Saga = FMath::Clamp(Saga, 1, 3);
	Begin();
}

// ------------------------------------------------------------------------------------------------
// Screen
// ------------------------------------------------------------------------------------------------

void SDragonNewSaga::OnActivated(const FDragonScreenArgs& Args, bool bFirst)
{
	SDragonScreen::OnActivated(Args, bFirst);
	if (!bFirst) return;
	// A new saga starts from the player's current preferences (they may have set them before).
	const FDragonUISettings& S = FDragonUISettings::Get();
	Choices.Difficulty = S.Difficulty;
	Choices.Custom[0] = S.HuntSight;
	Choices.Custom[1] = S.HuntAim;
	Choices.Custom[2] = S.HuntGrip;
	Choices.Custom[3] = S.HuntPursuit;
	Choices.Guidance = S.Guidance;
	Choices.HudMode = S.HudMode == EDragonHudMode::Off ? EDragonHudMode::Contextual : S.HudMode;
	Choices.Saga = 0;
	Step = 0;
	GoToStep(FMath::Clamp(Args.Step, 1, 4), 1);
}

void SDragonNewSaga::OnDeactivated()
{
	LeavePreview();
	SDragonScreen::OnDeactivated();
}

TSharedPtr<SWidget> SDragonNewSaga::GetInitialFocus() const
{
	if (Step == 4 && BeginButton.IsValid()) return BeginButton;
	const int32 Want = ChosenIndex(Step);
	if (OptionWidgets.IsValidIndex(Want) && OptionWidgets[Want].IsValid()) return OptionWidgets[Want];
	if (OptionWidgets.Num() > 0 && OptionWidgets[0].IsValid()) return OptionWidgets[0];
	return ConstCastSharedRef<SDragonNewSaga>(SharedThis(this));
}

bool SDragonNewSaga::HandleBack()
{
	// Out of the Custom sliders first, then a step back; on step 1 the screen closes.
	if (Step == 1 && OptionWidgets.Num() > 4)
	{
		for (int32 i = 4; i < OptionWidgets.Num(); ++i)
		{
			if (OptionWidgets[i].IsValid() && DragonWidgets::HasUserFocus(*OptionWidgets[i]) && FSlateApplication::IsInitialized())
			{
				FSlateApplication::Get().SetUserFocus(0, OptionWidgets[(int32)EDragonDifficulty::Custom], EFocusCause::Navigation);
				return true;
			}
		}
	}
	if (Step > 1)
	{
		DragonWidgets::Sound(EUiSfx::Back);
		GoToStep(Step - 1, -1);
		return true;
	}
	LeavePreview();
	return false;
}

FReply SDragonNewSaga::OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent)
{
	// Sliders take Left/Right but not Accept; on the Custom sliders Accept means "these numbers".
	if (Step == 1 && DragonWidgets::IsAccept(InKeyEvent))
	{
		for (int32 i = OptionCount(1); i < OptionWidgets.Num(); ++i)
		{
			if (OptionWidgets[i].IsValid() && DragonWidgets::HasUserFocus(*OptionWidgets[i]))
			{
				Choose((int32)EDragonDifficulty::Custom);
				return FReply::Handled();
			}
		}
	}
	return SDragonScreen::OnKeyDown(MyGeometry, InKeyEvent);
}

bool SDragonNewSaga::HandleMenuAction(EDragonAction Action)
{
	switch (Action)
	{
	case EDragonAction::MenuAccept:
	{
		// Reaches here from the action bar, or from a widget that does not take Accept itself
		// (the Custom sliders: Accept there confirms Custom).
		for (int32 i = 0; i < OptionWidgets.Num(); ++i)
		{
			const TSharedPtr<SWidget>& W = OptionWidgets[i];
			if (!W.IsValid() || !DragonWidgets::HasUserFocus(*W)) continue;
			if (W == BeginButton) StaticCastSharedPtr<SDragonButton>(W)->Activate();
			else if (Step == 1 && i >= OptionCount(1)) Choose((int32)EDragonDifficulty::Custom);
			else StaticCastSharedPtr<SDragonMenuItem>(W)->Activate();
			return true;
		}
		return false;
	}
	case EDragonAction::MenuTabPrev:
		if (Step > 1) { GoToStep(Step - 1, -1); return true; }
		return false;
	case EDragonAction::MenuTabNext:
		if (Step < 4) { GoToStep(Step + 1, 1); return true; }
		return false;
	default:
		return false;
	}
}

void SDragonNewSaga::GetActionBar(TArray<FDragonActionBarItem>& Out) const
{
	FDragonActionBarItem Choose;
	Choose.Action = (uint8)EDragonAction::MenuAccept;
	Choose.Label = Str(Step == 4 ? TEXT("ui.fe.bar.select") : TEXT("ui.newsaga.bar.choose"));
	Out.Add(Choose);
	FDragonActionBarItem Back;
	Back.Action = (uint8)EDragonAction::MenuBack;
	Back.Label = Str(TEXT("ui.fe.bar.back"));
	Out.Add(Back);
	FDragonActionBarItem Steps;
	Steps.Action = (uint8)EDragonAction::MenuTabNext;
	Steps.Label = Str(TEXT("ui.newsaga.bar.steps"));
	Out.Add(Steps);
}

void SDragonNewSaga::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	// The options themselves (the Custom sliders are reached from Custom, not by plain navigation).
	const int32 N = Step <= 3 ? FMath::Min(OptionWidgets.Num(), OptionCount(Step)) : OptionWidgets.Num();
	for (int32 i = 0; i < N; ++i)
	{
		if (OptionWidgets[i].IsValid()) Out.Add(OptionWidgets[i].ToSharedRef());
	}
}

TOptional<FSlateRenderTransform> SDragonNewSaga::GetPaneTransform() const
{
	if (FDragonUIStyle::IsReducedMotion() || !SwapT.IsRunning()) return TOptional<FSlateRenderTransform>();
	// The panes slide 12 px in the direction of travel as they fade in (Panel motion).
	return FSlateRenderTransform(FVector2f((1.f - SwapT.Value()) * 12.f * SwapDir, 0.f));
}

FLinearColor SDragonNewSaga::GetPaneTint() const
{
	return FLinearColor(1.f, 1.f, 1.f, SwapT.Value());
}

FLinearColor SDragonNewSaga::GetHeaderTint() const
{
	return FLinearColor(1.f, 1.f, 1.f, FMath::Clamp(HeaderT.Value(), 0.f, 1.f));
}

int32 SDragonNewSaga::OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
	FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const
{
	FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
	const float W = P.W(), H = P.H();
	const FLinearColor Clear = FDragonUIStyle::Color(EDragonColor::Night, 0.f);
	P.PushAlpha(1.f);   // presence comes from the base (render opacity on the whole screen)
	// The flyover stays sharp behind New Saga: soft bands seat the header and the action bar, and
	// a gentle wash behind the panes (lighter on the preview step, where the HUD must read).
	const float Hd = FMath::Clamp(HeaderT.Value(), 0.f, 1.f);
	if (Hd > 0.f) P.RectV(0.f, 0.f, W, 260.f, FDragonUIStyle::Color(EDragonColor::Night, 0.55f * Hd), Clear);
	if (Step != 3)
	{
		P.RectV(0.f, H - 160.f, W, 160.f, Clear, FDragonUIStyle::Color(EDragonColor::Night, 0.5f));
		P.RectH(0.f, 0.f, W * 0.62f, H, FDragonUIStyle::Color(EDragonColor::Night, 0.35f), Clear);
	}
	else
	{
		// The preview's bottom band: Scrim from clear to 0.70 over 260 px, then held to the edge, so
		// the words and the options read over bright water while the top stays the HUD's own.
		FLinearColor Sc = FDragonUIStyle::Color(EDragonColor::Scrim);
		Sc.A = 0.70f;
		const float Y0 = H - PreviewBandH;
		P.RectV(0.f, Y0, W, 260.f, FDragonUIStyle::WithAlpha(Sc, 0.f), Sc);
		P.Rect(0.f, Y0 + 260.f, W, PreviewBandH - 260.f, Sc);
	}
	P.PopAlpha();
	return SDragonScreen::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, P.EndLayer() + 1, InWidgetStyle, bParentEnabled);
}
