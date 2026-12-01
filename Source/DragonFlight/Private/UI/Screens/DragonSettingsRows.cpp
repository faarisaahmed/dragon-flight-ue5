#include "UI/Screens/SDragonSettingsPage.h"
#include "DragonFlight.h"
#include "DragonGameMode.h"
#include "DragonIds.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonButton.h"
#include "UI/Widgets/SDragonChoice.h"
#include "UI/Widgets/SDragonGlyph.h"
#include "UI/Widgets/SDragonScrollBox.h"
#include "UI/Widgets/SDragonSettingRow.h"
#include "UI/Widgets/SDragonSlider.h"
#include "UI/Widgets/SDragonTabBar.h"
#include "UI/Widgets/SDragonText.h"
#include "UI/Widgets/SDragonToggle.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Framework/Application/SlateApplication.h"
#include "GameFramework/GameUserSettings.h"
#include "Internationalization/Text.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SLeafWidget.h"

// Every row of the Settings page, per category (IMPL_M1C §6.1, SYS_UI §4.2), with its description
// (ui.set.<row>.desc in settings.csv). Rows bind straight to FDragonUISettings: a choice or toggle
// edits at once, a slider shows its live value while dragged and commits (saves, applies) on release
// or on each key step. What applies now and what is only stored is FDragonSettingsApply's comment.
//
// Settings that already have an owner are read and written THROUGH that owner, exactly as the canvas
// menu did (ADragonHUD::DrawSettings): the quality preset (ADragonPlayerController::Quality), the
// render resolution (RenderRes, with its "Now rendering at ..." line), full screen and vsync
// (UGameUserSettings), mouse sensitivity and invert (SetMouseScale / SetInvertY). Their values are
// cached here (FMirror) and refreshed on change, so painting never reads the ini.

namespace
{
	using EG = EDragonSettingsGroup;
	constexpr float ControlW = 320.f;
	constexpr float LabelInset = 28.f;

	FText Str(const TCHAR* Key)
	{
		return FDragonStrings::Get(FName(Key));
	}

	FText StrF(const FString& Key)
	{
		return FDragonStrings::Get(FName(*Key));
	}

	const FDragonUISettings& Cur() { return FDragonUISettings::Get(); }
	const FDragonUISettings& Def() { return FDragonUISettings::Defaults(); }

	/** ui.set.<Prefix>.<Id> for each option id, in enum order. */
	TArray<FText> Options(const TCHAR* Prefix, std::initializer_list<const TCHAR*> Ids)
	{
		TArray<FText> Out;
		for (const TCHAR* Id : Ids) Out.Add(StrF(FString::Printf(TEXT("ui.set.%s.%s"), Prefix, Id)));
		return Out;
	}

	UWorld* RowsWorld()
	{
		return (GEngine && GEngine->GameViewport) ? GEngine->GameViewport->GetWorld() : nullptr;
	}

	ADragonPlayerController* LocalPC()
	{
		UWorld* World = RowsWorld();
		return World ? Cast<ADragonPlayerController>(World->GetFirstPlayerController()) : nullptr;
	}

	// --- value formats -----------------------------------------------------------------------------

	FText Number(float V, int32 Decimals)
	{
		FNumberFormattingOptions O;
		O.MinimumFractionalDigits = Decimals;
		O.MaximumFractionalDigits = Decimals;
		O.UseGrouping = false;
		return FText::AsNumber(V, &O);
	}

	FText Fmt(const TCHAR* Key, const FText& N)
	{
		FFormatNamedArguments A;
		A.Add(TEXT("n"), N);
		return FDragonStrings::Format(FName(Key), A);
	}

	SDragonSlider::FFormat Percent() { return SDragonSlider::FFormat::CreateLambda([](float V) { return Fmt(TEXT("ui.set.fmt.pct"), Number(V * 100.f, 0)); }); }
	SDragonSlider::FFormat Seconds(int32 Decimals) { return SDragonSlider::FFormat::CreateLambda([Decimals](float V) { return Fmt(TEXT("ui.set.fmt.s"), Number(V, Decimals)); }); }
	SDragonSlider::FFormat Multiple() { return SDragonSlider::FFormat::CreateLambda([](float V) { return Fmt(TEXT("ui.set.fmt.x"), Number(V, 2)); }); }
	SDragonSlider::FFormat Degrees() { return SDragonSlider::FFormat::CreateLambda([](float V) { return Fmt(TEXT("ui.set.fmt.deg"), Number(V, 0)); }); }

	FText SignedEV(float EV)
	{
		// "+0.3 EV", "-0.5 EV", "0.0 EV": the sign is the information.
		const float R = FMath::RoundToFloat(EV * 10.f) / 10.f;
		const FString N = FMath::IsNearlyZero(R) ? FString(TEXT("0.0")) : FString::Printf(TEXT("%+.1f"), R);
		return Fmt(TEXT("ui.set.fmt.ev"), FText::FromString(N));
	}

	// --- the owners' values (see the file comment) ---------------------------------------------------

	struct FMirror
	{
		int32 RenderRes = 0;
		float MouseScale = 1.f;
		bool bInvertMouse = false;
		FText RenderNow;

		void Refresh()
		{
			RenderRes = ADragonPlayerController::GetRenderResMode();
			MouseScale = ADragonPlayerController::GetMouseScale();
			bInvertMouse = ADragonPlayerController::GetInvertY();
			FFormatNamedArguments A;
			A.Add(TEXT("res"), FText::FromString(ADragonPlayerController::GetRenderResLabel()));
			RenderNow = FDragonStrings::Format(TEXT("ui.set.render_res.now"), A);
		}
	};

	FMirror& Mirror()
	{
		static FMirror M;
		return M;
	}

	UGameUserSettings* GameSettings()
	{
		return GEngine ? GEngine->GetGameUserSettings() : nullptr;
	}

	/**
	 * Runs Do and puts keyboard/pad focus back where it was. Engine settings re-apply the input mode
	 * (ADragonPlayerController::ReleasePointer focuses the screen's focus target), and the row the
	 * player just changed must keep focus.
	 */
	void KeepFocus(TFunctionRef<void()> Do)
	{
		TSharedPtr<SWidget> Before;
		if (FSlateApplication::IsInitialized())
		{
			FSlateApplication& App = FSlateApplication::Get();
			Before = App.GetUserFocusedWidget(App.GetUserIndexForKeyboard());
		}
		Do();
		if (Before.IsValid() && FSlateApplication::IsInitialized())
		{
			FSlateApplication& App = FSlateApplication::Get();
			const int32 User = App.GetUserIndexForKeyboard();
			if (App.GetUserFocusedWidget(User) != Before) App.SetUserFocus(User, Before, EFocusCause::SetDirectly);
		}
	}

	/** Applying engine settings can hand the mouse back to the game viewport: free it again for the menu (ADragonPlayerController::Quality's rule). */
	void ReleasePointerAgain(ADragonPlayerController* PC)
	{
		if (PC && PC->Screen != 0 && !FParse::Param(FCommandLine::Get(), TEXT("GamePointer"))) PC->ReleasePointer();
	}

	// --- generic controls bound to FDragonUISettings ---------------------------------------------------

	template <typename TEnum>
	TSharedRef<SWidget> EnumChoice(TEnum FDragonUISettings::* Field, EG Group, const TArray<FText>& Opts)
	{
		return SNew(SDragonChoice)
			.Options(Opts)
			.Width(ControlW)
			.Selected_Lambda([Field]() { return (int32)(Cur().*Field); })
			.OnChanged_Lambda([Field, Group](int32 V)
			{
				FDragonUISettings::Edit(Group, [Field, V](FDragonUISettings& S) { S.*Field = (TEnum)V; });
			});
	}

	/** A bool shown as two named options (24-hour / 12-hour, Hold / Toggle). TrueIndex = which option means true. */
	TSharedRef<SWidget> BoolChoice(bool FDragonUISettings::* Field, EG Group, const TArray<FText>& Opts, int32 TrueIndex)
	{
		return SNew(SDragonChoice)
			.Options(Opts)
			.Width(ControlW)
			.Selected_Lambda([Field, TrueIndex]() { return (Cur().*Field) ? TrueIndex : 1 - TrueIndex; })
			.OnChanged_Lambda([Field, Group, TrueIndex](int32 V)
			{
				FDragonUISettings::Edit(Group, [Field, V, TrueIndex](FDragonUISettings& S) { S.*Field = V == TrueIndex; });
			});
	}

	TSharedRef<SWidget> Toggle(bool FDragonUISettings::* Field, EG Group)
	{
		return SNew(SDragonToggle)
			.IsOn_Lambda([Field]() { return Cur().*Field; })
			.OnToggled_Lambda([Field, Group](bool bOn)
			{
				FDragonUISettings::Edit(Group, [Field, bOn](FDragonUISettings& S) { S.*Field = bOn; });
			});
	}

	/**
	 * A slider on a float field. Step and FineStep are in the field's units (converted to the
	 * widget's fraction of the range). bLive previews the engine side while dragging without saving
	 * (volumes: you hear the level as you set it).
	 */
	TSharedRef<SWidget> Slider(float FDragonUISettings::* Field, EG Group, float Min, float Max, float Step, float FineStep, const SDragonSlider::FFormat& Format, bool bLive = false)
	{
		const TSharedRef<TOptional<float>> Live = MakeShared<TOptional<float>>();
		const float Range = FMath::Max(Max - Min, 1e-4f);
		return SNew(SDragonSlider)
			.Min(Min)
			.Max(Max)
			.Step(Step / Range)
			.FineStep(FineStep / Range)
			.Width(ControlW)
			.Format(Format)
			.Value_Lambda([Field, Live]() { return Live->IsSet() ? Live->GetValue() : Cur().*Field; })
			.OnChanged_Lambda([Field, Group, Live, bLive](float V)
			{
				*Live = V;
				if (bLive)
				{
					FDragonUISettings Preview = Cur();
					Preview.*Field = V;
					FDragonSettingsApply::Apply(Preview, Group, RowsWorld());
				}
			})
			.OnCommitted_Lambda([Field, Group, Live](float V)
			{
				Live->Reset();
				FDragonUISettings::Edit(Group, [Field, V](FDragonUISettings& S) { S.*Field = V; });
			});
	}

	template <typename T>
	TAttribute<bool> Changed(T FDragonUISettings::* Field)
	{
		return TAttribute<bool>::CreateLambda([Field]() { return !(Cur().*Field == Def().*Field); });
	}

	TAttribute<bool> ChangedF(float FDragonUISettings::* Field)
	{
		return TAttribute<bool>::CreateLambda([Field]() { return !FMath::IsNearlyEqual(Cur().*Field, Def().*Field, 1e-3f); });
	}

	template <typename T>
	FSimpleDelegate Reset(T FDragonUISettings::* Field, EG Group)
	{
		return FSimpleDelegate::CreateLambda([Field, Group]()
		{
			FDragonUISettings::Edit(Group, [Field](FDragonUISettings& S) { S.*Field = FDragonUISettings::Defaults().*Field; });
		});
	}

	TAttribute<EVisibility> VisibleIf(TFunction<bool()> Test)
	{
		return TAttribute<EVisibility>::CreateLambda([Test = MoveTemp(Test)]() { return Test() ? EVisibility::Visible : EVisibility::Collapsed; });
	}

	EG GroupFor(EDragonSettingsCategory Cat)
	{
		switch (Cat)
		{
		case EDragonSettingsCategory::Gameplay: return EG::Gameplay;
		case EDragonSettingsCategory::Hud: return EG::Hud;
		case EDragonSettingsCategory::Display: return EG::Display;
		case EDragonSettingsCategory::Audio: return EG::Audio;
		case EDragonSettingsCategory::Controls: return EG::Controls;
		case EDragonSettingsCategory::Accessibility: return EG::Access;
		case EDragonSettingsCategory::Data: return EG::Data;
		default: return EG::None;
		}
	}

	/** A hairline fading out to the right: section heads end softly, never with a hard stop. */
	class SDragonSectionLine : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonSectionLine) {}
		SLATE_END_ARGS()

		void Construct(const FArguments&) { SetCanTick(false); }
		virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(8.0, 1.0); }
		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const FLinearColor C = FDragonUIStyle::Color(EDragonColor::BronzeDim);
			P.RectH(0.f, 0.f, P.W(), 1.f, C, FDragonUIStyle::WithAlpha(C, 0.f));
			return P.EndLayer();
		}
	};
}

// ------------------------------------------------------------------------------------------------
// Row plumbing
// ------------------------------------------------------------------------------------------------

TSharedRef<SDragonSettingRow> SDragonSettingsPage::AddControlRow(const TCHAR* Id, const TSharedRef<SWidget>& Control, const TAttribute<bool>& IsChanged,
	const FSimpleDelegate& OnReset, const TAttribute<EVisibility>& Visibility)
{
	const FString Key = FString::Printf(TEXT("ui.set.%s"), Id);
	// "[HudCycle]" in a description becomes that action's glyph (the footer is rich text).
	const FText Desc = FText::FromString(FDragonGlyphDecorator::MarkupActions(StrF(Key + TEXT(".desc")).ToString()));
	const TSharedRef<TWeakPtr<SDragonSettingRow>> Self = MakeShared<TWeakPtr<SDragonSettingRow>>();
	TSharedRef<SDragonSettingRow> Row = SNew(SDragonSettingRow)
		.Label(StrF(Key))
		.Description(Desc)
		.IsChanged(IsChanged)
		.OnReset(OnReset)
		.OnFocused_Lambda([this, Self]() { OnRowFocused(*Self); })
		[
			Control
		];
	*Self = Row;
	if (Visibility.IsSet()) Row->SetVisibility(Visibility);
	RowChanged.Add(IsChanged);
	RowVisible.Add(Visibility);
	AddRow(Row);
	return Row;
}

void SDragonSettingsPage::AddRow(const TSharedRef<SDragonSettingRow>& Row)
{
	if (!bSectionHasRows && SectionHead.IsValid() && Row->GetLabel().ToString().Equals(SectionText, ESearchCase::IgnoreCase))
	{
		SectionHead->SetVisibility(EVisibility::Collapsed);
	}
	bSectionHasRows = true;
	Rows.Add(Row);
	RowsBox->AddSlot()
	[
		SNew(SDragonEdgeFade)
		[
			Row
		]
	];
	// The stagger: 40 ms a row, capped at 8 (SYS_UI §1.5 Rise).
	Row->PlayEnter(EnterIndex++);
}

void SDragonSettingsPage::AddSection(const TCHAR* Id, const TAttribute<EVisibility>& Visibility)
{
	const bool bFirst = EnterIndex == 0;
	const FText SecText = StrF(FString::Printf(TEXT("ui.set.sec.%s"), Id));
	TSharedRef<SWidget> Head = SNew(SBox)
		.Padding(FMargin(LabelInset, bFirst ? 2.f : 30.f, 0.f, 8.f))
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			[
				SNew(SDragonText)
				.Text(SecText)
				.Type(EDragonType::Eyebrow)
				.Color(EDragonColor::Bronze)
				.bRise(true)
				.RiseDelay(DragonStaggerDelay(EnterIndex))
			]
			+ SHorizontalBox::Slot()
			.FillWidth(1.f)
			.VAlign(VAlign_Center)
			.Padding(14.f, 1.f, 0.f, 0.f)
			[
				SNew(SDragonSectionLine)
			]
		];
	if (Visibility.IsSet()) Head->SetVisibility(Visibility);
	RowsBox->AddSlot()
	[
		SNew(SDragonEdgeFade)
		[
			Head
		]
	];
	++EnterIndex;
	// Only a header with no visibility rule of its own may be dropped (AddRow decides).
	SectionHead = Visibility.IsSet() ? TSharedPtr<SWidget>() : TSharedPtr<SWidget>(Head);
	SectionText = SecText.ToString();
	bSectionHasRows = false;
}

void SDragonSettingsPage::AddExtra(const TSharedRef<SWidget>& Widget, const FMargin& Padding, const TAttribute<EVisibility>& Visibility)
{
	if (Visibility.IsSet()) Widget->SetVisibility(Visibility);
	RowsBox->AddSlot()
	.Padding(Padding)
	[
		SNew(SDragonEdgeFade)
		[
			Widget
		]
	];
	++EnterIndex;
}

void SDragonSettingsPage::AddResetCategoryButton()
{
	FFormatNamedArguments A;
	A.Add(TEXT("category"), CategoryName(Category));
	const FText Desc = FDragonStrings::Format(TEXT("ui.set.reset_category.desc"), A);
	AddExtra(
		SNew(SBox)
		.HAlign(HAlign_Left)
		[
			SNew(SDragonButton)
			.Text(FDragonStrings::Format(TEXT("ui.set.reset_category"), A))
			.Style(EDragonButtonStyle::Danger)
			.HoldSeconds(0.8f)
			.MinWidth(260.f)
			.OnClicked_Lambda([this]() { ResetCategory(Category); })
			.OnFocused_Lambda([this, Desc]() { SetDescription(Desc); })
		],
		FMargin(LabelInset, 34.f, 0.f, 14.f));
}

void SDragonSettingsPage::ResetCategory(EDragonSettingsCategory Cat)
{
	FDragonUISettings::ResetGroup(GroupFor(Cat));
	// The owners' settings go back too: render resolution (Auto), mouse sensitivity and invert.
	// Quality, full screen and vsync have no "default" worth returning to (the first-run benchmark
	// chose the preset), so a reset leaves them as the player set them.
	ADragonPlayerController* PC = LocalPC();
	if (Cat == EDragonSettingsCategory::Display && PC && ADragonPlayerController::GetRenderResMode() != 0) PC->RenderRes(0);
	if (Cat == EDragonSettingsCategory::Controls && PC)
	{
		PC->SetMouseScale(1.f);
		PC->SetInvertY(false);
	}
	Mirror().Refresh();
	DragonWidgets::Sound(EUiSfx::Accept);
	FFormatNamedArguments A;
	A.Add(TEXT("category"), CategoryName(Cat));
	SetDescription(FDragonStrings::Format(TEXT("ui.set.reset_done"), A));
	UE_LOG(LogDragon, Log, TEXT("[UI] settings: category %d reset to defaults"), (int32)Cat);
}

// ------------------------------------------------------------------------------------------------
// Gameplay
// ------------------------------------------------------------------------------------------------

void SDragonSettingsPage::BuildGameplay()
{
	using S = FDragonUISettings;
	const TAttribute<EVisibility> Custom = VisibleIf([]() { return Cur().Difficulty == EDragonDifficulty::Custom; });

	AddSection(TEXT("hunt"));
	AddControlRow(TEXT("hunt"), EnumChoice(&S::Difficulty, EG::Gameplay, Options(TEXT("hunt"), { TEXT("gentle"), TEXT("watchful"), TEXT("relentless"), TEXT("custom") })),
		Changed(&S::Difficulty), Reset(&S::Difficulty, EG::Gameplay));
	AddControlRow(TEXT("hunt_sight"), Slider(&S::HuntSight, EG::Gameplay, 0.5f, 1.5f, 0.05f, 0.01f, Multiple()), ChangedF(&S::HuntSight), Reset(&S::HuntSight, EG::Gameplay), Custom);
	AddControlRow(TEXT("hunt_aim"), Slider(&S::HuntAim, EG::Gameplay, 0.5f, 1.5f, 0.05f, 0.01f, Multiple()), ChangedF(&S::HuntAim), Reset(&S::HuntAim, EG::Gameplay), Custom);
	AddControlRow(TEXT("hunt_grip"), Slider(&S::HuntGrip, EG::Gameplay, 0.5f, 1.5f, 0.05f, 0.01f, Multiple()), ChangedF(&S::HuntGrip), Reset(&S::HuntGrip, EG::Gameplay), Custom);
	AddControlRow(TEXT("hunt_pursuit"), Slider(&S::HuntPursuit, EG::Gameplay, 0.5f, 1.5f, 0.05f, 0.01f, Multiple()), ChangedF(&S::HuntPursuit), Reset(&S::HuntPursuit, EG::Gameplay), Custom);

	AddSection(TEXT("help"));
	AddControlRow(TEXT("guidance"), EnumChoice(&S::Guidance, EG::Gameplay, Options(TEXT("guidance"), { TEXT("marked"), TEXT("told") })),
		Changed(&S::Guidance), Reset(&S::Guidance, EG::Gameplay));
	AddControlRow(TEXT("struggle"), EnumChoice(&S::Struggle, EG::Gameplay, Options(TEXT("struggle"), { TEXT("alternate"), TEXT("holdassist"), TEXT("auto") })),
		Changed(&S::Struggle), Reset(&S::Struggle, EG::Gameplay));
	AddControlRow(TEXT("landing_assist"), Toggle(&S::bLandingAssist, EG::Gameplay), Changed(&S::bLandingAssist), Reset(&S::bLandingAssist, EG::Gameplay));
	AddControlRow(TEXT("aim_assist"), EnumChoice(&S::AimAssist, EG::Gameplay, Options(TEXT("aim_assist"), { TEXT("off"), TEXT("light"), TEXT("strong") })),
		Changed(&S::AimAssist), Reset(&S::AimAssist, EG::Gameplay));

	AddSection(TEXT("camera"));
	AddControlRow(TEXT("cam_trail"), Slider(&S::CamTrailDelayS, EG::Gameplay, 0.3f, 3.f, 0.1f, 0.05f, Seconds(1)), ChangedF(&S::CamTrailDelayS), Reset(&S::CamTrailDelayS, EG::Gameplay));
	AddControlRow(TEXT("cam_distance"), Slider(&S::CamDistance, EG::Gameplay, 0.7f, 1.4f, 0.05f, 0.01f, Percent()), ChangedF(&S::CamDistance), Reset(&S::CamDistance, EG::Gameplay));

	AddSection(TEXT("units"));
	// Units and clock feed FDragonUIFormat, which reads them on every format (HUD, hub header, chart).
	AddControlRow(TEXT("units"), EnumChoice(&S::Units, EG::Gameplay, Options(TEXT("units"), { TEXT("mphmetres"), TEXT("metric"), TEXT("imperial") })),
		Changed(&S::Units), Reset(&S::Units, EG::Gameplay));
	AddControlRow(TEXT("clock"), BoolChoice(&S::bClock24, EG::Gameplay, Options(TEXT("clock"), { TEXT("24"), TEXT("12") }), 0),
		Changed(&S::bClock24), Reset(&S::bClock24, EG::Gameplay));
}

// ------------------------------------------------------------------------------------------------
// HUD
// ------------------------------------------------------------------------------------------------

void SDragonSettingsPage::BuildHud()
{
	using S = FDragonUISettings;

	AddSection(TEXT("hud"));
	AddControlRow(TEXT("hud_mode"), EnumChoice(&S::HudMode, EG::Hud, Options(TEXT("hud_mode"), { TEXT("contextual"), TEXT("full"), TEXT("minimal"), TEXT("off") })),
		Changed(&S::HudMode), Reset(&S::HudMode, EG::Hud));
	// The old "Show the flight display" switch: off is the HUD layer's mode Off (prompts and subtitles stay).
	AddControlRow(TEXT("show_hud"), Toggle(&S::bShowHud, EG::Hud), Changed(&S::bShowHud), Reset(&S::bShowHud, EG::Hud));
	AddControlRow(TEXT("reticle"), EnumChoice(&S::Reticle, EG::Hud, Options(TEXT("reticle"), { TEXT("aimonly"), TEXT("always"), TEXT("dot") })),
		Changed(&S::Reticle), Reset(&S::Reticle, EG::Hud));

	AddSection(TEXT("elements"));
	struct FElementRow { const TCHAR* Id; EHudElement Element; };
	static const FElementRow Elements[] = {
		{ TEXT("el_compass"), EHudElement::Compass }, { TEXT("el_objective"), EHudElement::Objective },
		{ TEXT("el_instruments"), EHudElement::Instruments }, { TEXT("el_condition"), EHudElement::Condition },
		{ TEXT("el_prompts"), EHudElement::Prompts }, { TEXT("el_reticle"), EHudElement::Reticle },
		{ TEXT("el_stamina"), EHudElement::Stamina }, { TEXT("el_markers"), EHudElement::Markers } };
	const TArray<FText> RuleNames = { Str(TEXT("ui.set.opt.auto")), Str(TEXT("ui.set.opt.always")), Str(TEXT("ui.set.opt.never")) };
	for (const FElementRow& E : Elements)
	{
		const int32 Index = (int32)E.Element;
		TSharedRef<SWidget> Choice = SNew(SDragonChoice)
			.Options(RuleNames)
			.Width(ControlW)
			.Selected_Lambda([Index]() { return (int32)Cur().ElementRules[Index]; })
			.OnChanged_Lambda([Index](int32 V)
			{
				FDragonUISettings::Edit(EG::Hud, [Index, V](FDragonUISettings& St) { St.ElementRules[Index] = (EHudElementRule)V; });
			});
		AddControlRow(E.Id, Choice,
			TAttribute<bool>::CreateLambda([Index]() { return Cur().ElementRules[Index] != Def().ElementRules[Index]; }),
			FSimpleDelegate::CreateLambda([Index]()
			{
				FDragonUISettings::Edit(EG::Hud, [Index](FDragonUISettings& St) { St.ElementRules[Index] = FDragonUISettings::Defaults().ElementRules[Index]; });
			}));
	}
	// The minimap arrives with the new chart (SYS_UI P4): shown, greyed, and it refuses to turn on.
	AddControlRow(TEXT("minimap"),
		SNew(SDragonToggle)
		.RenderOpacity(0.45f)
		.IsOn_Lambda([]() { return false; })
		.OnToggled_Lambda([](bool) { DragonWidgets::Sound(EUiSfx::Deny); }),
		TAttribute<bool>(), FSimpleDelegate());
	AddControlRow(TEXT("vision_cones"), Toggle(&S::bVisionCones, EG::Hud), Changed(&S::bVisionCones), Reset(&S::bVisionCones, EG::Hud));

	AddSection(TEXT("layout"));
	AddControlRow(TEXT("ui_scale"), Slider(&S::UiScale, EG::Hud, 0.8f, 1.5f, 0.05f, 0.01f, Percent()), ChangedF(&S::UiScale), Reset(&S::UiScale, EG::Hud));
	AddControlRow(TEXT("safe_area"), Slider(&S::SafeArea, EG::Hud, 0.85f, 1.f, 0.01f, 0.01f, Percent()), ChangedF(&S::SafeArea), Reset(&S::SafeArea, EG::Hud));
	AddControlRow(TEXT("ultrawide"), EnumChoice(&S::Ultrawide, EG::Hud, Options(TEXT("ultrawide"), { TEXT("full"), TEXT("clamp") })),
		Changed(&S::Ultrawide), Reset(&S::Ultrawide, EG::Hud));
}

// ------------------------------------------------------------------------------------------------
// Display
// ------------------------------------------------------------------------------------------------

void SDragonSettingsPage::BuildDisplay()
{
	using S = FDragonUISettings;
	Mirror().Refresh();

	AddSection(TEXT("graphics"));
	// Quality: ADragonPlayerController::Quality, the same call the canvas menu and F2 make (it
	// applies, re-scales the render and frees the pointer again).
	AddControlRow(TEXT("quality"),
		SNew(SDragonChoice)
		.Options(Options(TEXT("quality"), { TEXT("0"), TEXT("1"), TEXT("2"), TEXT("3"), TEXT("4") }))
		.Width(ControlW)
		.Selected_Lambda([]() { const UGameUserSettings* GUS = GameSettings(); return GUS ? FMath::Clamp(GUS->GetOverallScalabilityLevel(), 0, 4) : 2; })
		.OnChanged_Lambda([](int32 V)
		{
			KeepFocus([V]() { if (ADragonPlayerController* PC = LocalPC()) PC->Quality(V); });
			// Auto render resolution follows the preset (810, or 1080 on Cinematic).
			Mirror().Refresh();
		}),
		TAttribute<bool>(), FSimpleDelegate());

	AddControlRow(TEXT("render_res"),
		SNew(SDragonChoice)
		.Options(Options(TEXT("render_res"), { TEXT("0"), TEXT("1"), TEXT("2"), TEXT("3"), TEXT("4"), TEXT("5") }))
		.Width(ControlW)
		.Selected_Lambda([]() { return Mirror().RenderRes; })
		.OnChanged_Lambda([](int32 V)
		{
			if (ADragonPlayerController* PC = LocalPC()) PC->RenderRes(V);
			Mirror().Refresh();
		}),
		TAttribute<bool>::CreateLambda([]() { return Mirror().RenderRes != 0; }),
		FSimpleDelegate::CreateLambda([]()
		{
			if (ADragonPlayerController* PC = LocalPC()) PC->RenderRes(0);
			Mirror().Refresh();
		}));
	// Today's line under the resolution, always in view (the canvas menu showed it the same way).
	AddExtra(
		SNew(SDragonText)
		.Text_Lambda([]() { return Mirror().RenderNow; })
		.Type(EDragonType::Small)
		.Color(EDragonColor::Faint),
		FMargin(LabelInset, 2.f, 0.f, 8.f));

	AddControlRow(TEXT("frame_limit"), EnumChoice(&S::FrameLimit, EG::Display, Options(TEXT("frame_limit"), { TEXT("auto"), TEXT("30"), TEXT("60"), TEXT("120"), TEXT("off") })),
		Changed(&S::FrameLimit), Reset(&S::FrameLimit, EG::Display));
	AddControlRow(TEXT("vsync"),
		SNew(SDragonToggle)
		.IsOn_Lambda([]() { const UGameUserSettings* GUS = GameSettings(); return GUS && GUS->IsVSyncEnabled(); })
		.OnToggled_Lambda([](bool bOn)
		{
			UGameUserSettings* GUS = GameSettings();
			if (!GUS) return;
			KeepFocus([GUS, bOn]()
			{
				GUS->SetVSyncEnabled(bOn);
				GUS->ApplyNonResolutionSettings();
				// Non-resolution settings include scalability, which resets the screen percentage: put ours back.
				ADragonPlayerController::ApplyRenderScale();
				GUS->SaveSettings();
				ReleasePointerAgain(LocalPC());
			});
		}),
		TAttribute<bool>(), FSimpleDelegate());

	AddSection(TEXT("screen"));
	// Full screen: exactly the canvas menu's toggle (WindowedFullscreen, ApplySettings, SaveSettings).
	AddControlRow(TEXT("fullscreen"),
		SNew(SDragonToggle)
		.IsOn_Lambda([]() { const UGameUserSettings* GUS = GameSettings(); return GUS && GUS->GetFullscreenMode() != EWindowMode::Windowed; })
		.OnToggled_Lambda([](bool bOn)
		{
			UGameUserSettings* GUS = GameSettings();
			if (!GUS) return;
			KeepFocus([GUS, bOn]()
			{
				GUS->SetFullscreenMode(bOn ? EWindowMode::WindowedFullscreen : EWindowMode::Windowed);
				GUS->ApplySettings(false);
				GUS->SaveSettings();
				ReleasePointerAgain(LocalPC());
			});
		}),
		TAttribute<bool>(), FSimpleDelegate());

	// Brightness: a sub-page (the calibration), its button showing the current bias. A quiet value
	// control ("Adjust  0.0 EV ›"), not Marcellus caps: those were the loudest words on the page
	// (round 2, item 15).
	struct FEVLabel { float EV = TNumericLimits<float>::Max(); FText Text; };
	const TSharedRef<FEVLabel> EVLabel = MakeShared<FEVLabel>();
	TSharedRef<SDragonButton> BrightButton = SNew(SDragonButton)
		.Style(EDragonButtonStyle::Value)
		.Height(40.f)
		.Text(Str(TEXT("ui.set.brightness.adjust")))
		.ValueText_Lambda([EVLabel]()
		{
			const float EV = Cur().BrightnessEV;
			if (EV != EVLabel->EV)
			{
				EVLabel->EV = EV;
				EVLabel->Text = SignedEV(EV);
			}
			return EVLabel->Text;
		})
		.OnClicked_Lambda([this]() { OpenBrightness(); });
	BrightnessButton = BrightButton;
	AddControlRow(TEXT("brightness"), BrightButton, ChangedF(&S::BrightnessEV), Reset(&S::BrightnessEV, EG::Display));
	AddControlRow(TEXT("fov"), Slider(&S::FieldOfView, EG::Display, 70.f, 110.f, 2.f, 1.f, Degrees()), ChangedF(&S::FieldOfView), Reset(&S::FieldOfView, EG::Display));

	AddSection(TEXT("image"));
	AddControlRow(TEXT("motion_blur"), Slider(&S::MotionBlur, EG::Display, 0.f, 1.f, 0.05f, 0.01f, Percent()), ChangedF(&S::MotionBlur), Reset(&S::MotionBlur, EG::Display));
	AddControlRow(TEXT("camera_shake"), Slider(&S::CameraShake, EG::Display, 0.f, 1.f, 0.05f, 0.01f, Percent()), ChangedF(&S::CameraShake), Reset(&S::CameraShake, EG::Display));
	AddControlRow(TEXT("film_grain"), Toggle(&S::bFilmGrain, EG::Display), Changed(&S::bFilmGrain), Reset(&S::bFilmGrain, EG::Display));
}

// ------------------------------------------------------------------------------------------------
// Audio
// ------------------------------------------------------------------------------------------------

void SDragonSettingsPage::BuildAudio()
{
	using S = FDragonUISettings;
	struct FVolumeRow { const TCHAR* Id; float S::* Field; };
	static const FVolumeRow Volumes[] = {
		{ TEXT("vol_master"), &S::VolMaster }, { TEXT("vol_music"), &S::VolMusic }, { TEXT("vol_effects"), &S::VolEffects },
		{ TEXT("vol_world"), &S::VolWorld }, { TEXT("vol_voices"), &S::VolVoices }, { TEXT("vol_ui"), &S::VolUI } };

	AddSection(TEXT("volume"));
	for (const FVolumeRow& V : Volumes)
	{
		// Live: the level is heard while the handle moves (master and interface apply now).
		AddControlRow(V.Id, Slider(V.Field, EG::Audio, 0.f, 1.f, 0.05f, 0.01f, Percent(), true), ChangedF(V.Field), Reset(V.Field, EG::Audio));
	}

	AddSection(TEXT("mix"));
	AddControlRow(TEXT("dyn_range"), EnumChoice(&S::DynRange, EG::Audio, Options(TEXT("dyn_range"), { TEXT("wide"), TEXT("night") })),
		Changed(&S::DynRange), Reset(&S::DynRange, EG::Audio));
	AddControlRow(TEXT("mono"), Toggle(&S::bMono, EG::Audio), Changed(&S::bMono), Reset(&S::bMono, EG::Audio));
	AddControlRow(TEXT("captions"), Toggle(&S::bSoundCaptions, EG::Audio), Changed(&S::bSoundCaptions), Reset(&S::bSoundCaptions, EG::Audio));
}

// ------------------------------------------------------------------------------------------------
// Controls
// ------------------------------------------------------------------------------------------------

void SDragonSettingsPage::BuildControls()
{
	using S = FDragonUISettings;
	Mirror().Refresh();
	// Open on the device in the player's hands; Z/C (LT/RT) flips the tab. (Set directly: the rows
	// are being rebuilt, so this is no time to move focus.)
	ControlsDevice = DragonWidgets::GlyphDevice();
	if (Rebind.IsValid()) Rebind->SetDevice(ControlsDevice);
	const TAttribute<EVisibility> Kbm = VisibleIf([this]() { return ControlsDevice == EUiInputDevice::KeyboardMouse; });
	const TAttribute<EVisibility> Pad = VisibleIf([this]() { return ControlsDevice == EUiInputDevice::Gamepad; });

	AddExtra(
		SNew(SDragonTabBar)
		.Tabs(TArray<FText>{ Str(TEXT("ui.set.device.kbm")), Str(TEXT("ui.set.device.pad")) })
		.Active_Lambda([this]() { return ControlsDevice == EUiInputDevice::Gamepad ? 1 : 0; })
		.bSmall(true)
		.OnTabClicked_Lambda([this](int32 Index)
		{
			const EUiInputDevice D = Index == 1 ? EUiInputDevice::Gamepad : EUiInputDevice::KeyboardMouse;
			if (D == ControlsDevice) return;
			DragonWidgets::Sound(EUiSfx::Tab);
			SetControlsDevice(D);
		}),
		FMargin(LabelInset, 0.f, 24.f, 6.f));

	// --- keyboard and mouse ------------------------------------------------------------------------
	AddSection(TEXT("mouse"), Kbm);
	{
		// Mouse sensitivity and invert live in the controller's own ini section (today's settings).
		const TSharedRef<TOptional<float>> Live = MakeShared<TOptional<float>>();
		TSharedRef<SWidget> Sens = SNew(SDragonSlider)
			.Min(0.25f)
			.Max(3.f)
			.Step(0.05f / 2.75f)
			.FineStep(0.01f / 2.75f)
			.Width(ControlW)
			.Format(Multiple())
			.Value_Lambda([Live]() { return Live->IsSet() ? Live->GetValue() : Mirror().MouseScale; })
			.OnChanged_Lambda([Live](float V) { *Live = V; })
			.OnCommitted_Lambda([Live](float V)
			{
				Live->Reset();
				if (ADragonPlayerController* PC = LocalPC()) PC->SetMouseScale(V);
				Mirror().Refresh();
			});
		AddControlRow(TEXT("mouse_sens"), Sens,
			TAttribute<bool>::CreateLambda([]() { return !FMath::IsNearlyEqual(Mirror().MouseScale, 1.f, 1e-3f); }),
			FSimpleDelegate::CreateLambda([]()
			{
				if (ADragonPlayerController* PC = LocalPC()) PC->SetMouseScale(1.f);
				Mirror().Refresh();
			}),
			Kbm);
		AddControlRow(TEXT("invert_mouse"),
			SNew(SDragonToggle)
			.IsOn_Lambda([]() { return Mirror().bInvertMouse; })
			.OnToggled_Lambda([](bool bOn)
			{
				if (ADragonPlayerController* PC = LocalPC()) PC->SetInvertY(bOn);
				Mirror().Refresh();
			}),
			TAttribute<bool>::CreateLambda([]() { return Mirror().bInvertMouse; }),
			FSimpleDelegate::CreateLambda([]()
			{
				if (ADragonPlayerController* PC = LocalPC()) PC->SetInvertY(false);
				Mirror().Refresh();
			}),
			Kbm);
	}

	// --- gamepad -----------------------------------------------------------------------------------
	AddSection(TEXT("sticks"), Pad);
	AddControlRow(TEXT("invert_pad"), Toggle(&S::bInvertYPad, EG::Controls), Changed(&S::bInvertYPad), Reset(&S::bInvertYPad, EG::Controls), Pad);
	AddControlRow(TEXT("stick_inner"), Slider(&S::StickInner, EG::Controls, 0.f, 0.4f, 0.01f, 0.01f, Percent()), ChangedF(&S::StickInner), Reset(&S::StickInner, EG::Controls), Pad);
	AddControlRow(TEXT("stick_outer"), Slider(&S::StickOuter, EG::Controls, 0.6f, 1.f, 0.01f, 0.01f, Percent()), ChangedF(&S::StickOuter), Reset(&S::StickOuter, EG::Controls), Pad);
	// Climb on R2 drives ADragonPawn::bPadClimbInvert (FDragonSettingsApply).
	AddControlRow(TEXT("climb_r2"), Toggle(&S::bPadClimbOnR2, EG::Controls), Changed(&S::bPadClimbOnR2), Reset(&S::bPadClimbOnR2, EG::Controls), Pad);
	AddControlRow(TEXT("takeoff_trigger"), Slider(&S::TakeoffTrigger, EG::Controls, 0.1f, 1.f, 0.05f, 0.01f, Percent()), ChangedF(&S::TakeoffTrigger), Reset(&S::TakeoffTrigger, EG::Controls), Pad);

	AddSection(TEXT("pad"), Pad);
	AddControlRow(TEXT("vibration"), Slider(&S::Vibration, EG::Controls, 0.f, 1.f, 0.05f, 0.01f, Percent()), ChangedF(&S::Vibration), Reset(&S::Vibration, EG::Controls), Pad);
	AddControlRow(TEXT("confirm"), BoolChoice(&S::bConfirmCircle, EG::Controls, Options(TEXT("confirm"), { TEXT("bottom"), TEXT("right") }), 1),
		Changed(&S::bConfirmCircle), Reset(&S::bConfirmCircle, EG::Controls), Pad);
	AddControlRow(TEXT("southpaw"), Toggle(&S::bSouthpaw, EG::Controls), Changed(&S::bSouthpaw), Reset(&S::bSouthpaw, EG::Controls), Pad);

	// --- both --------------------------------------------------------------------------------------
	AddSection(TEXT("timing"));
	AddControlRow(TEXT("double_tap"), Slider(&S::DoubleTapS, EG::Controls, 0.15f, 0.6f, 0.01f, 0.01f, Seconds(2)), ChangedF(&S::DoubleTapS), Reset(&S::DoubleTapS, EG::Controls));

	AddSection(TEXT("holds"));
	const TArray<FText> HoldToggle = { Str(TEXT("ui.set.opt.hold")), Str(TEXT("ui.set.opt.toggle")) };
	AddControlRow(TEXT("toggle_land"), BoolChoice(&S::bToggleLand, EG::Controls, HoldToggle, 1), Changed(&S::bToggleLand), Reset(&S::bToggleLand, EG::Controls));
	AddControlRow(TEXT("toggle_aim"), BoolChoice(&S::bToggleAim, EG::Controls, HoldToggle, 1), Changed(&S::bToggleAim), Reset(&S::bToggleAim, EG::Controls));
	AddControlRow(TEXT("toggle_sprint"), BoolChoice(&S::bToggleSprint, EG::Controls, HoldToggle, 1), Changed(&S::bToggleSprint), Reset(&S::bToggleSprint, EG::Controls));
	AddControlRow(TEXT("toggle_interact"), BoolChoice(&S::bToggleInteract, EG::Controls, HoldToggle, 1), Changed(&S::bToggleInteract), Reset(&S::bToggleInteract, EG::Controls));

	AddSection(TEXT("prompts"));
	AddControlRow(TEXT("prompts"), EnumChoice(&S::PromptStyle, EG::Controls, Options(TEXT("prompts"), { TEXT("auto"), TEXT("keyboard"), TEXT("xbox"), TEXT("playstation") })),
		Changed(&S::PromptStyle), Reset(&S::PromptStyle, EG::Controls));

	// --- the rebinding table and the generated reference (SDragonRebindPanel) -------------------------
	AddSection(TEXT("bindings"));
	if (Rebind.IsValid()) AddExtra(Rebind.ToSharedRef(), FMargin(0.f, 2.f, 0.f, 0.f));
}

// ------------------------------------------------------------------------------------------------
// Accessibility
// ------------------------------------------------------------------------------------------------

void SDragonSettingsPage::BuildAccess()
{
	using S = FDragonUISettings;
	// Colour-blind, high contrast, reduce motion and text scale rebuild fonts and tokens (Style).
	const EG StyleGroup = EG::Access | EG::Style;

	AddSection(TEXT("subtitles"));
	AddControlRow(TEXT("subtitles"), Toggle(&S::bSubtitles, EG::Access), Changed(&S::bSubtitles), Reset(&S::bSubtitles, EG::Access));
	AddControlRow(TEXT("sub_size"), EnumChoice(&S::SubtitleSize, EG::Access, Options(TEXT("sub_size"), { TEXT("s"), TEXT("m"), TEXT("l"), TEXT("xl") })),
		Changed(&S::SubtitleSize), Reset(&S::SubtitleSize, EG::Access));
	AddControlRow(TEXT("sub_bg"), Slider(&S::SubtitleBackground, EG::Access, 0.f, 1.f, 0.05f, 0.01f, Percent()), ChangedF(&S::SubtitleBackground), Reset(&S::SubtitleBackground, EG::Access));
	AddControlRow(TEXT("speaker_names"), Toggle(&S::bSpeakerNames, EG::Access), Changed(&S::bSpeakerNames), Reset(&S::bSpeakerNames, EG::Access));
	AddControlRow(TEXT("speaker_colours"), Toggle(&S::bSpeakerColours, EG::Access), Changed(&S::bSpeakerColours), Reset(&S::bSpeakerColours, EG::Access));
	AddControlRow(TEXT("sub_direction"), Toggle(&S::bSubtitleDirection, EG::Access), Changed(&S::bSubtitleDirection), Reset(&S::bSubtitleDirection, EG::Access));
	AddControlRow(TEXT("ambient"), EnumChoice(&S::AmbientSubs, EG::Access, Options(TEXT("ambient"), { TEXT("off"), TEXT("near"), TEXT("all") })),
		Changed(&S::AmbientSubs), Reset(&S::AmbientSubs, EG::Access));

	AddSection(TEXT("vision"));
	AddControlRow(TEXT("colour_blind"), EnumChoice(&S::ColourBlind, StyleGroup, Options(TEXT("colour_blind"), { TEXT("off"), TEXT("protan"), TEXT("deutan"), TEXT("tritan") })),
		Changed(&S::ColourBlind), Reset(&S::ColourBlind, StyleGroup));
	AddControlRow(TEXT("high_contrast"), Toggle(&S::bHighContrast, StyleGroup), Changed(&S::bHighContrast), Reset(&S::bHighContrast, StyleGroup));
	AddControlRow(TEXT("text_scale"), Slider(&S::TextScale, StyleGroup, 0.8f, 1.5f, 0.05f, 0.01f, Percent()), ChangedF(&S::TextScale), Reset(&S::TextScale, StyleGroup));

	AddSection(TEXT("motion"));
	AddControlRow(TEXT("reduce_motion"), Toggle(&S::bReduceMotion, StyleGroup), Changed(&S::bReduceMotion), Reset(&S::bReduceMotion, StyleGroup));
	AddControlRow(TEXT("reduce_flashes"), Toggle(&S::bReduceFlashes, EG::Access), Changed(&S::bReduceFlashes), Reset(&S::bReduceFlashes, EG::Access));

	AddSection(TEXT("effort"));
	AddControlRow(TEXT("hold_toggle_all"), Toggle(&S::bHoldToToggleAll, EG::Access), Changed(&S::bHoldToToggleAll), Reset(&S::bHoldToToggleAll, EG::Access));
	// Off or 50 %: nothing in between (FDragonUISettings::Sanitize snaps it).
	AddControlRow(TEXT("snare_slow"),
		SNew(SDragonChoice)
		.Options(Options(TEXT("snare_slow"), { TEXT("off"), TEXT("half") }))
		.Width(ControlW)
		.Selected_Lambda([]() { return Cur().SnareSlowTime > 0.25f ? 1 : 0; })
		.OnChanged_Lambda([](int32 V)
		{
			FDragonUISettings::Edit(EG::Access, [V](FDragonUISettings& St) { St.SnareSlowTime = V == 1 ? 0.5f : 0.f; });
		}),
		ChangedF(&S::SnareSlowTime), Reset(&S::SnareSlowTime, EG::Access));
}

// ------------------------------------------------------------------------------------------------
// Data & privacy
// ------------------------------------------------------------------------------------------------

void SDragonSettingsPage::BuildData()
{
	using S = FDragonUISettings;

	// Turning a report on says exactly what is sent, first (SYS_UI §11.9); turning it off is instant.
	auto ReportToggle = [this](bool S::* Field, const TCHAR* BodyKey) -> TSharedRef<SWidget>
	{
		return SNew(SDragonToggle)
			.IsOn_Lambda([Field]() { return Cur().*Field; })
			.OnToggled_Lambda([this, Field, BodyKey](bool bOn)
			{
				if (!bOn)
				{
					FDragonUISettings::Edit(EG::Data, [Field](FDragonUISettings& St) { St.*Field = false; });
					return;
				}
				UDragonUISubsystem* UI = UDragonUISubsystem::Get(nullptr);
				if (!UI) return;
				FDragonModalSpec Spec;
				Spec.Id = FName(TEXT("settings_reports"));
				Spec.Title = Str(TEXT("ui.set.report_modal.title"));
				Spec.Body = FText::FromString(FDragonGlyphDecorator::MarkupActions(Str(BodyKey).ToString()));
				FDragonModalOption On;
				On.Label = Str(TEXT("ui.set.report_modal.on"));
				FDragonModalOption Off;
				Off.Label = Str(TEXT("ui.set.report_modal.off"));
				Off.bDefault = true;
				Spec.Options = { On, Off };
				Spec.OnChoice = [Field](int32 Choice, bool)
				{
					if (Choice == 0) FDragonUISettings::Edit(EG::Data, [Field](FDragonUISettings& St) { St.*Field = true; });
				};
				if (FSlateApplication::IsInitialized())
				{
					FSlateApplication& App = FSlateApplication::Get();
					PendingFocus = App.GetUserFocusedWidget(App.GetUserIndexForKeyboard());
				}
				UI->ShowModal(Spec);
			});
	};

	AddSection(TEXT("reports"));
	AddControlRow(TEXT("crash_reports"), ReportToggle(&S::bCrashReports, TEXT("ui.set.report_modal.crash")), Changed(&S::bCrashReports), Reset(&S::bCrashReports, EG::Data));
	AddControlRow(TEXT("f8_reports"), ReportToggle(&S::bF8Reports, TEXT("ui.set.report_modal.f8")), Changed(&S::bF8Reports), Reset(&S::bF8Reports, EG::Data));
#if !UE_BUILD_SHIPPING
	// Development builds keep today's reporting whatever the switch says (IMPL_M1C §6.2): say so.
	AddExtra(
		SNew(SDragonText)
		.Text(Str(TEXT("ui.set.dev_note")))
		.Type(EDragonType::Small)
		.Color(EDragonColor::Faint)
		.AutoWrap(true),
		FMargin(LabelInset, 6.f, 24.f, 4.f));
#endif

	AddSection(TEXT("about"));
	AddControlRow(TEXT("credits"),
		SNew(SDragonButton)
		.Style(EDragonButtonStyle::Value)   // quiet, like every value (round 2, item 15)
		.Height(40.f)
		.Text(Str(TEXT("ui.set.credits.open")))
		.OnClicked_Lambda([this]()
		{
			if (UDragonUISubsystem* UI = UDragonUISubsystem::Get(nullptr))
			{
				FDragonScreenArgs Args;
				Args.bFromFrontEnd = bStandalone;
				UI->Push(EDragonScreen::Credits, Args);
			}
		}),
		TAttribute<bool>(), FSimpleDelegate());
}
