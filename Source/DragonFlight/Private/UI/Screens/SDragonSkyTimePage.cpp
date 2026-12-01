#include "UI/Screens/SDragonJourneyPage.h"
#include "UI/Widgets/SDragonChoice.h"
#include "UI/Widgets/SDragonToggle.h"
#include "UI/Widgets/SDragonSettingRow.h"
#include "UI/Widgets/SDragonText.h"
#include "UI/Widgets/SDragonPanel.h"
#include "UI/Widgets/SDragonRule.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUIMotion.h"
#include "DragonSky.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonIds.h"
#include "DragonFlight.h"
#include "Widgets/SLeafWidget.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Input/Events.h"
#include "Input/NavigationReply.h"
#include "Rendering/DrawElements.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"

// SDragonSkyTimePage lives in SDragonJourneyPage.h (it is a Journey sub-page); this file is its own
// translation unit, so the include above is "its own header".

namespace
{
	/** Remembered across hub visits: the canvas page kept it on the long-lived HUD actor. */
	float GSavedDayLength = 48.f;

	/** The page's weather choices in order (Fair reads as Clear, as the canvas page did). */
	const EDragonWeather GSkies[] = { EDragonWeather::Clear, EDragonWeather::Overcast, EDragonWeather::Rain, EDragonWeather::Storm, EDragonWeather::Fog };

	struct FQuickTime
	{
		const TCHAR* Key;
		float Hours;
	};
	const FQuickTime GQuick[] = {
		{ TEXT("ui.sky.quick.dawn"), 5.4f },
		{ TEXT("ui.sky.quick.morning"), 9.f },
		{ TEXT("ui.sky.quick.noon"), 12.75f },
		{ TEXT("ui.sky.quick.evening"), 18.5f },
		{ TEXT("ui.sky.quick.sunset"), 20.6f },
		{ TEXT("ui.sky.quick.night"), 0.5f } };
	constexpr int32 GNumSkies = (int32)UE_ARRAY_COUNT(GSkies);
	constexpr int32 GNumQuick = (int32)UE_ARRAY_COUNT(GQuick);

	UWorld* SkyWorld()
	{
		return GEngine && GEngine->GameViewport ? GEngine->GameViewport->GetWorld() : nullptr;
	}

	ADragonSky* SkyNow()
	{
		return ADragonSky::Get(SkyWorld());
	}

	/** A beat holds the weather (UDragonWorldStateSubsystem::LockWeather): the Sky row refuses. */
	bool IsWeatherHeld()
	{
		const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(SkyWorld());
		return WS && WS->IsWeatherLocked();
	}

	FText Str(const TCHAR* Key)
	{
		return FDragonStrings::Get(FName(Key));
	}

	/** Hours apart on the 24 h circle. */
	float CircularGap(float A, float B)
	{
		const float D = FMath::Abs(FMath::Fmod(A - B + 36.f, 24.f) - 12.f);
		return 12.f - D;
	}

	/**
	 * The time of day, pad-first (the canvas page's band + slider, as one control):
	 *
	 *   ◆ Time of day                                              06:40
	 *   ▕▓▓▓▓▓▒▒░░░░░░░░░░░░░░░◆░░░░░░░░░░░░▒▒▓▓▓▓▓▏   night shaded, golden hours warm
	 *    00          06          12          18          24
	 *
	 * Left/Right step 15 minutes (5 with the fine modifier) and wrap past midnight; click or drag on
	 * the band to set it. The band is painted exactly like ADragonHUD::DrawWeather's (96 cells).
	 */
	class SDragonTimeScrubber : public SLeafWidget
	{
	public:
		DECLARE_DELEGATE_OneParam(FOnHours, float);

		SLATE_BEGIN_ARGS(SDragonTimeScrubber) {}
			SLATE_ATTRIBUTE(float, Hours)
			SLATE_ARGUMENT(FText, Label)
			SLATE_EVENT(FOnHours, OnChanged)
			SLATE_EVENT(FSimpleDelegate, OnFocused)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			Hours = InArgs._Hours;
			Label = InArgs._Label.ToString();
			OnChanged = InArgs._OnChanged;
			OnFocused = InArgs._OnFocused;
			FocusT.Snap(0.f);
		}

		virtual FVector2D ComputeDesiredSize(float LayoutScaleMultiplier) const override { return FVector2D(640.0, 96.0); }
		virtual bool SupportsKeyboardFocus() const override { return true; }

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const float Focus = FocusT.Value();
			const float H = FMath::Fmod(FMath::Max(Hours.Get(12.f), 0.f), 24.f);

			// Label row: the settings rows' grammar, label at their 28 px inset (round 2, item 19: it sat
			// 10 px left of every other row). No focus diamond here: the hour's diamond below is the
			// screen's one Ember accent; focus shows as the Frost label and the brighter top edge.
			const float LabelX = 28.f;
			const FLinearColor LabelC = FMath::Lerp(FDragonUIStyle::Color(EDragonColor::Mist), FDragonUIStyle::Color(EDragonColor::Frost), Focus);
			P.Txt(Label, LabelX, 6.f, EDragonType::Body, LabelC, 0.f, EDragonTextFx::None);
			const int32 Minute = FMath::FloorToInt(H * 60.f);
			if (Minute != CachedMinute)
			{
				CachedMinute = Minute;
				ClockStr = FDragonUIFormat::Clock(H).ToString();
			}
			P.Digits(ClockStr, P.W(), 0.f, EDragonType::Numeral, FDragonUIStyle::Color(EDragonColor::Frost), 1.f, 26.f);

			// The band: night shaded, the day pale, the golden hours warm, as ONE gradient (96 abutting
			// cells overlapped into a white tick every quarter hour: a debug ruler, round 2 item 19).
			const float BX = LabelX, BW = P.W() - LabelX, BH = 8.f, BY = BandY() + 4.f;
			FLinearColor Stops[97];
			for (int32 k = 0; k <= 96; ++k)
			{
				const float Hr = k * 0.25f;
				const float Day = FMath::Clamp(FMath::Min(Hr - 4.5f, 21.5f - Hr) / 1.5f, 0.f, 1.f);
				const float Gold = FMath::Clamp(1.f - FMath::Min(FMath::Abs(Hr - 5.5f), FMath::Abs(Hr - 20.8f)) / 1.2f, 0.f, 1.f);
				FLinearColor C = FMath::Lerp(FLinearColor(0.05f, 0.07f, 0.16f, 0.9f), FLinearColor(0.45f, 0.58f, 0.70f, 0.75f), Day);
				Stops[k] = FMath::Lerp(C, FLinearColor(0.85f, 0.55f, 0.32f, 0.85f), Gold * 0.7f);
			}
			P.GradientH(BX, BY, BW, BH, MakeArrayView(Stops, 97));
			P.NextLayer();
			// One 1 px Bronze top edge (brighter when focused) instead of an incised box.
			P.Rect(BX, BY - 1.f, BW, 1.f, FDragonUIStyle::Color(EDragonColor::Bronze, FMath::Lerp(0.55f, 1.f, Focus)));

			// Hour ticks under the band: every hour a white hairline @ 0.18, every six BronzeDim and
			// longer, labelled in Micro 13 Mist.
			const FLinearColor HourTick(1.f, 1.f, 1.f, 0.18f);
			const FLinearColor SixTick = FDragonUIStyle::Color(EDragonColor::BronzeDim);
			const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
			for (int32 h = 0; h <= 24; ++h)
			{
				const float X = BX + h / 24.f * BW;
				const bool bMajor = h % 6 == 0;
				P.Rect(X - 0.5f, BY + BH + 3.f, 1.f, bMajor ? 7.f : 4.f, bMajor ? SixTick : HourTick);
				if (bMajor) P.Txt(HourLabels[h / 6], X, BY + BH + 12.f, EDragonType::Micro, Mist, 0.5f, EDragonTextFx::None);
			}

			// The hour: a Frost needle through the band and the Ember diamond above it.
			const float HX = BX + H / 24.f * BW;
			P.Rect(HX - 1.f, BY - 4.f, 2.f, BH + 8.f, FDragonUIStyle::Color(EDragonColor::Frost));
			P.Diamond(HX, BY - 10.f, 5.5f, FDragonUIStyle::Color(EDragonColor::Ember), true);
			return P.EndLayer();
		}

		virtual FNavigationReply OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent) override
		{
			const EUINavigation Dir = InNavigationEvent.GetNavigationType();
			if (Dir == EUINavigation::Left || Dir == EUINavigation::Right)
			{
				const float Step = DragonWidgets::IsFineModifierDown() ? 5.f / 60.f : 0.25f;
				const float H = Hours.Get(12.f);
				// Snap to the step grid first, so a held key walks 06:00, 06:15... not 06:07, 06:22.
				const float Grid = FMath::GridSnap(H, Step);
				float Next = Dir == EUINavigation::Right ? (Grid > H + 1e-3f ? Grid : Grid + Step) : (Grid < H - 1e-3f ? Grid : Grid - Step);
				Next = FMath::Fmod(Next + 24.f, 24.f);
				Set(Next);
				return FNavigationReply::Stop();
			}
			return SLeafWidget::OnNavigation(MyGeometry, InNavigationEvent);
		}

		virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
			bDragging = true;
			SetFromLocalX(MyGeometry, MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition()).X);
			return FReply::Handled().CaptureMouse(SharedThis(this)).SetUserFocus(SharedThis(this), EFocusCause::Mouse);
		}

		virtual FReply OnMouseButtonUp(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			if (MouseEvent.GetEffectingButton() != EKeys::LeftMouseButton) return FReply::Unhandled();
			if (!bDragging) return HasMouseCapture() ? FReply::Handled().ReleaseMouseCapture() : FReply::Unhandled();
			bDragging = false;
			return FReply::Handled().ReleaseMouseCapture();
		}

		virtual FReply OnMouseMove(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			if (!bDragging || !HasMouseCapture()) return FReply::Unhandled();
			SetFromLocalX(MyGeometry, MyGeometry.AbsoluteToLocal(MouseEvent.GetScreenSpacePosition()).X);
			return FReply::Handled();
		}

		virtual void OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			SLeafWidget::OnMouseEnter(MyGeometry, MouseEvent);
			DragonWidgets::HoverFocus(SharedThis(this));
		}

		virtual FReply OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent) override
		{
			FocusT.Play(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
			DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
			DragonWidgets::Sound(EUiSfx::Focus);
			OnFocused.ExecuteIfBound();
			return FReply::Handled();
		}

		virtual void OnFocusLost(const FFocusEvent& InFocusEvent) override
		{
			FocusT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
			DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
			bDragging = false;
			DragonWidgets::DropMouseCapture(*this);   // a drag cut short by focus must hand the mouse back
		}

	private:
		static float BandY() { return 46.f; }

		void SetFromLocalX(const FGeometry& G, float LocalX)
		{
			const float BX = 28.f, BW = (float)G.GetLocalSize().X - BX;   // the band's left edge (OnPaint: LabelX)
			const float T = FMath::Clamp((LocalX - BX) / FMath::Max(BW, 1.f), 0.f, 0.9999f);
			// Drags land on whole minutes: the clock never shows a value the band cannot. They tick
			// once per hour crossed, not per minute (a drag would otherwise rattle).
			const float NewHours = FMath::RoundToFloat(T * 24.f * 60.f) / 60.f;
			const bool bHourCrossed = FMath::FloorToInt(NewHours) != FMath::FloorToInt(Hours.Get(NewHours));
			Set(NewHours, bHourCrossed);
		}

		void Set(float NewHours, bool bSound = true)
		{
			NewHours = FMath::Clamp(NewHours, 0.f, 23.9999f);
			if (FMath::IsNearlyEqual(NewHours, Hours.Get(-1.f), 1e-4f)) return;
			OnChanged.ExecuteIfBound(NewHours);
			Invalidate(EInvalidateWidgetReason::Paint);
			if (bSound) DragonWidgets::Sound(EUiSfx::Step);
		}

		TAttribute<float> Hours;
		FString Label;
		FOnHours OnChanged;
		FSimpleDelegate OnFocused;
		FDragonTween FocusT;
		bool bDragging = false;
		mutable int32 CachedMinute = -1;
		mutable FString ClockStr;
		const FString HourLabels[5] = { TEXT("00"), TEXT("06"), TEXT("12"), TEXT("18"), TEXT("24") };
	};
}

void SDragonSkyTimePage::Construct(const FArguments& InArgs)
{
	SavedDayLength = GSavedDayLength;
	Description = Str(TEXT("ui.sky.sky.desc"));

	TArray<FText> SkyNames;
	for (EDragonWeather W : GSkies) SkyNames.Add(FDragonUIFormat::Weather((uint8)W));
	TArray<FText> QuickNames;
	for (const FQuickTime& Q : GQuick) QuickNames.Add(Str(Q.Key));

	auto Focused = [this](const FText& Desc)
	{
		return FSimpleDelegate::CreateSPLambda(this, [this, Desc]() { Description = Desc; });
	};

	TSharedPtr<SDragonChoice> SkyChoice, QuickChoice;
	TSharedPtr<SDragonToggle> AutoToggle, PassesToggle;
	TSharedPtr<SDragonTimeScrubber> Scrubber;
	const float ControlW = 340.f;

	TSharedRef<SWidget> SkyRow = SNew(SDragonSettingRow)
		.Label(Str(TEXT("ui.sky.sky")))
		.Description(Str(TEXT("ui.sky.sky.desc")))
		.OnFocused(Focused(Str(TEXT("ui.sky.sky.desc"))))
		[
			SAssignNew(SkyChoice, SDragonChoice)
			// Held by a beat: not focusable or clickable at all (the note under the row says why), so
			// the control can never animate to a weather the sky will not take.
			.IsEnabled_Lambda([]() { return !IsWeatherHeld(); })
			.Options(SkyNames)
			.Width(ControlW)
			.Selected_Lambda([]() -> int32
			{
				const ADragonSky* Sky = SkyNow();
				if (!Sky) return 0;
				const EDragonWeather Now = Sky->Weather == EDragonWeather::Fair ? EDragonWeather::Clear : Sky->Weather;
				for (int32 i = 0; i < GNumSkies; ++i)
					if (GSkies[i] == Now) return i;
				return 0;
			})
			.OnChanged_Lambda([](int32 Index)
			{
				ADragonSky* Sky = SkyNow();
				if (!Sky || Index < 0 || Index >= GNumSkies) return;
				if (IsWeatherHeld())
				{
					// The choice reads the sky back, so it springs back to the held weather.
					DragonWidgets::Sound(EUiSfx::Deny);
					return;
				}
				// Choosing a sky stops the automatic changes, exactly as the canvas page did.
				Sky->bAutoWeather = false;
				Sky->SetWeather(GSkies[Index], false, 8.f);
				UE_LOG(LogDragon, Log, TEXT("[UI] sky: weather %d"), (int32)GSkies[Index]);
			})
		];

	TSharedRef<SWidget> HeldNote = SNew(SBox)
		.Padding(FMargin(28.f, 0.f, 0.f, 6.f))
		.Visibility_Lambda([]() { return IsWeatherHeld() ? EVisibility::SelfHitTestInvisible : EVisibility::Collapsed; })
		[
			SNew(SDragonText)
			.Text(Str(TEXT("ui.story.weather_held")))
			.Type(EDragonType::Small)
			.Color(EDragonColor::Amber)
		];

	TSharedRef<SWidget> AutoRow = SNew(SDragonSettingRow)
		.Label(Str(TEXT("ui.sky.auto")))
		.Description(Str(TEXT("ui.sky.auto.desc")))
		.OnFocused(Focused(Str(TEXT("ui.sky.auto.desc"))))
		[
			SAssignNew(AutoToggle, SDragonToggle)
			.IsEnabled_Lambda([]() { return !IsWeatherHeld(); })
			.IsOn_Lambda([]() { const ADragonSky* Sky = SkyNow(); return Sky && Sky->bAutoWeather; })
			.OnToggled_Lambda([](bool bOn)
			{
				ADragonSky* Sky = SkyNow();
				if (!Sky) return;
				if (IsWeatherHeld())
				{
					DragonWidgets::Sound(EUiSfx::Deny);
					return;
				}
				Sky->bAutoWeather = bOn;
			})
		];

	TSharedRef<SWidget> TimeBlock = SAssignNew(Scrubber, SDragonTimeScrubber)
		.Label(Str(TEXT("ui.sky.time")))
		.Hours_Lambda([]() { const ADragonSky* Sky = SkyNow(); return Sky ? Sky->Hours : 12.f; })
		.OnChanged_Lambda([](float NewHours)
		{
			if (ADragonSky* Sky = SkyNow()) Sky->Hours = FMath::Clamp(NewHours / 24.f, 0.f, 0.9999f) * 24.f;
		})
		.OnFocused(Focused(Str(TEXT("ui.sky.time.desc"))));

	TSharedRef<SWidget> QuickRow = SNew(SDragonSettingRow)
		.Label(Str(TEXT("ui.sky.quick")))
		.Description(Str(TEXT("ui.sky.quick.desc")))
		.OnFocused(Focused(Str(TEXT("ui.sky.quick.desc"))))
		[
			SAssignNew(QuickChoice, SDragonChoice)
			.Options(QuickNames)
			.Width(ControlW)
			.Selected_Lambda([]() -> int32
			{
				// The nearest preset on the clock face, so stepping always moves to the next one.
				const ADragonSky* Sky = SkyNow();
				const float H = Sky ? Sky->Hours : 12.f;
				int32 Best = 0;
				float BestGap = TNumericLimits<float>::Max();
				for (int32 i = 0; i < GNumQuick; ++i)
				{
					const float Gap = CircularGap(H, GQuick[i].Hours);
					if (Gap < BestGap) { BestGap = Gap; Best = i; }
				}
				return Best;
			})
			.OnChanged_Lambda([](int32 Index)
			{
				if (Index < 0 || Index >= GNumQuick) return;
				if (ADragonSky* Sky = SkyNow()) Sky->Hours = GQuick[Index].Hours;
			})
		];

	TSharedRef<SWidget> PassesRow = SNew(SDragonSettingRow)
		.Label(Str(TEXT("ui.sky.passes")))
		.Description(Str(TEXT("ui.sky.passes.desc")))
		.OnFocused(Focused(Str(TEXT("ui.sky.passes.desc"))))
		[
			SAssignNew(PassesToggle, SDragonToggle)
			.IsOn_Lambda([]() { const ADragonSky* Sky = SkyNow(); return Sky && Sky->DayLengthMinutes > 0.f; })
			.OnToggled_Lambda([this](bool bOn)
			{
				ADragonSky* Sky = SkyNow();
				if (!Sky) return;
				if (!bOn)
				{
					// Stopping the clock remembers how long a day was, so starting it again restores it.
					if (Sky->DayLengthMinutes > 0.f) SavedDayLength = GSavedDayLength = Sky->DayLengthMinutes;
					Sky->DayLengthMinutes = 0.f;
				}
				else
				{
					Sky->DayLengthMinutes = SavedDayLength > 0.f ? SavedDayLength : 48.f;
				}
			})
		];

	const float S = FDragonUIStyle::Space(EDragonSpace::S);
	ChildSlot
	[
		SNew(SBox)
		.WidthOverride(1000.f)
		[
			SNew(SDragonPanel)
			.Title(Str(TEXT("ui.sky.title")))
			.Padding(FMargin(44.f, 36.f))
			[
				SNew(SVerticalBox)
				+ SVerticalBox::Slot().AutoHeight()[ SkyRow ]
				+ SVerticalBox::Slot().AutoHeight()[ HeldNote ]
				+ SVerticalBox::Slot().AutoHeight()[ AutoRow ]
				+ SVerticalBox::Slot().AutoHeight().Padding(0.f, S * 1.5f, 0.f, S)[ TimeBlock ]
				+ SVerticalBox::Slot().AutoHeight()[ QuickRow ]
				+ SVerticalBox::Slot().AutoHeight()[ PassesRow ]
				+ SVerticalBox::Slot().AutoHeight().Padding(0.f, S * 2.f, 0.f, 0.f)
				[
					SNew(SDragonRule)
					.Width(220.f)
					.bHairline(true)
					.bCentredKnot(false)
					.Color(EDragonColor::BronzeDim)
				]
				+ SVerticalBox::Slot().AutoHeight().Padding(0.f, S, 0.f, 0.f)
				[
					SNew(SBox)
					.MinDesiredHeight(44.f)
					[
						SNew(SDragonText)
						.Text_Lambda([this]() { return Description; })
						.Type(EDragonType::Small)
						.Color(EDragonColor::Faint)
						.AutoWrap(true)
					]
				]
			]
		]
	];

	Rows = { SkyChoice, AutoToggle, Scrubber, QuickChoice, PassesToggle };
}

TSharedPtr<SWidget> SDragonSkyTimePage::GetInitialFocus() const
{
	// The first control that can take focus (Sky and its toggle are disabled while a beat holds the weather).
	for (const TSharedPtr<SWidget>& Row : Rows)
		if (Row.IsValid() && Row->IsEnabled()) return Row;
	return Rows.Num() ? Rows.Last() : TSharedPtr<SWidget>();
}

void SDragonSkyTimePage::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	for (const TSharedPtr<SWidget>& Row : Rows)
		if (Row.IsValid() && Row->IsEnabled()) Out.Add(Row.ToSharedRef());
}
