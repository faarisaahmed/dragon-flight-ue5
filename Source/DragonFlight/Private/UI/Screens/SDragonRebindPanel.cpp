#include "UI/Screens/SDragonSettingsPage.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIMotion.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUISubsystem.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonButton.h"
#include "UI/Widgets/SDragonGlyph.h"
#include "UI/Widgets/SDragonKeyBindRow.h"
#include "UI/Widgets/SDragonText.h"
#include "Framework/Application/SlateApplication.h"
#include "Input/Events.h"
#include "Input/Reply.h"
#include "InputCoreTypes.h"
#include "Widgets/DeclarativeSyntaxSupport.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SCompoundWidget.h"
#include "Widgets/SLeafWidget.h"

// The rebinding table (SYS_UI §12.2) and the generated controls reference (§7.3): the old F1 page,
// built from FDragonActions so it can never drift from the real keys again.
//
// Layout note: SDragonKeyBindRow lays its cells out after a filling label, so a row with the "also"
// cell (a third keyboard key) or with a lock instead of a Reset chip would push its key columns
// sideways. Each row here gets the right padding that makes up the difference, so the three key
// columns line up down the whole table and under the column headings.

namespace
{
	constexpr float MarkW = 24.f;           // SDragonKeyBindRow's focus mark column
	constexpr float CellW = 132.f;          // its key cells
	constexpr float CellGap = 8.f;
	constexpr float AlsoSlot = 136.f;       // the "also" cell with its gap
	constexpr float ChipSlot = 96.f;        // Reset chip column (12 gap + 84)
	constexpr float LockSlot = 40.f;        // lock mark column (12 gap + 28)
	constexpr float LabelInset = 28.f;      // where every label in the pane starts
	constexpr float CaptureSeconds = 5.f;   // SYS_UI §12.2
	constexpr float RefGlyphPx = 26.f;      // caps and mouse glyphs as tall as their 18 px labels read (round 2, item 16)

	FText Str(const TCHAR* Key)
	{
		return FDragonStrings::Get(FName(Key));
	}

	void FocusUser(const TSharedPtr<SWidget>& Widget)
	{
		if (!Widget.IsValid() || !FSlateApplication::IsInitialized()) return;
		FSlateApplication::Get().SetUserFocus(FSlateApplication::Get().GetUserIndexForKeyboard(), Widget, EFocusCause::SetDirectly);
	}

	bool IsPadSlot(EDragonBindSlot Slot)
	{
		return Slot == EDragonBindSlot::Pad0 || Slot == EDragonBindSlot::Pad1;
	}

	/** SDragonKeyBindRow's own rule for the "also" cell (it exists for Sink: Ctrl, C and K). */
	bool HasAlsoCell(EDragonAction Action)
	{
		const FDragonActions& Act = FDragonActions::Get();
		return Act.DefaultBinding(Action).Kbm.Num() >= 3 || Act.KeyInSlot(Action, EDragonBindSlot::Kbm2).IsValid();
	}

	const TCHAR* SlotKey(EDragonBindSlot Slot)
	{
		switch (Slot)
		{
		case EDragonBindSlot::Kbm1: return TEXT("ui.set.rebind.slot.kbm1");
		case EDragonBindSlot::Kbm2: return TEXT("ui.set.rebind.slot.kbm2");
		case EDragonBindSlot::Pad0: return TEXT("ui.set.rebind.slot.pad0");
		case EDragonBindSlot::Pad1: return TEXT("ui.set.rebind.slot.pad1");
		default: return TEXT("ui.set.rebind.slot.kbm0");
		}
	}

	FText WithAction(const TCHAR* Key, EDragonAction Action)
	{
		FFormatNamedArguments A;
		A.Add(TEXT("action"), FDragonActions::Get().Label(Action));
		return FDragonStrings::Format(FName(Key), A);
	}

	FText WithActionAndKey(const TCHAR* Key, EDragonAction Action, const FKey& K)
	{
		FFormatNamedArguments A;
		A.Add(TEXT("action"), FDragonActions::Get().Label(Action));
		A.Add(TEXT("key"), FDragonActions::KeyLabel(K));
		return FDragonStrings::Format(FName(Key), A);
	}

	/** Groups in table order: flight before camera even though CruiseReset (flight) follows the camera actions in the enum. */
	const TCHAR* const GroupOrder[] = { TEXT("flight"), TEXT("camera"), TEXT("verbs"), TEXT("global"), TEXT("menu"), TEXT("dev") };

	bool IsShownGroup(const TCHAR* Group)
	{
#if UE_BUILD_SHIPPING
		// Dev keys are compiled out of player builds (ROADMAP C34): no rows for them either.
		if (FCString::Strcmp(Group, TEXT("dev")) == 0) return false;
#endif
		return true;
	}

	/**
	 * The capture overlay (SYS_UI §12.2), hosted by the Settings page over its whole pane so it is in
	 * view wherever the table has scrolled to. The ring empties over the 5 s the capture waits; it is
	 * information, so Reduce Motion keeps it (only the fade-in shortens).
	 */
	class SDragonCaptureOverlay : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonCaptureOverlay) {}
			SLATE_ATTRIBUTE(bool, IsOpen)
			SLATE_ATTRIBUTE(FText, ActionName)
			SLATE_ATTRIBUTE(FText, SlotName)
			SLATE_ATTRIBUTE(FText, GroupName)
			SLATE_ATTRIBUTE(bool, IsPad)
			SLATE_ATTRIBUTE(double, StartedAt)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			IsOpen = InArgs._IsOpen;
			ActionName = InArgs._ActionName;
			SlotName = InArgs._SlotName;
			GroupName = InArgs._GroupName;
			IsPad = InArgs._IsPad;
			StartedAt = InArgs._StartedAt;
			FadeT.Snap(0.f);
			SetVisibility(TAttribute<EVisibility>::CreateLambda([this]() { return IsOpen.Get(false) || FadeT.Value() > 0.01f ? EVisibility::Visible : EVisibility::Collapsed; }));
		}

		virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(8.0, 8.0); }

		virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override
		{
			SLeafWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
			const bool bOpen = IsOpen.Get(false);
			if (bOpen != bWasOpen)
			{
				bWasOpen = bOpen;
				if (bOpen) FadeT.Play(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
				else FadeT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
			}
			// The ring moves every frame while open; nothing paints once it has faded.
			if (bOpen || FadeT.IsRunning()) Invalidate(EInvalidateWidgetReason::Paint);
		}

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			const float A = FadeT.Value();
			if (A <= 0.f) return LayerId;
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const float W = P.W(), H = P.H();
			P.PushAlpha(A);
			// The list dims to a quarter (the pulsing cell still shows through, so the place is not lost)
			// and the capture gets a surface of its own: a hero panel, so no row, slider or rule of the
			// table can run through its words (round 2, item 7).
			P.Rect(0.f, 0.f, W, H, FDragonUIStyle::Color(EDragonColor::Night, 0.75f));
			const float CX = W * 0.5f;
			const float CY = H * 0.5f;
			const float PW = FMath::Min(560.f, W - 32.f), PH = 300.f;
			const float PX = CX - PW * 0.5f, PY = CY - PH * 0.5f;
			P.SoftRect(PX, PY + 6.f, PW, PH, 28.f, FLinearColor(0.f, 0.f, 0.f, 0.45f));
			// Glass @ 0.97 overall: a 0.7 base under the panel's own 0.90 glass.
			P.Rect(PX, PY, PW, PH, FDragonUIStyle::WithAlpha(FDragonUIStyle::Color(EDragonColor::Glass), 0.7f / FMath::Max(FDragonUIStyle::Color(EDragonColor::Glass).A, 0.01f)));
			P.Panel(PX, PY, PW, PH, 1.f, true);
			P.NextLayer();

			const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);
			const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
			const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
			const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);

			// The eyebrow names the action's group ("FLIGHT"): "KEY" said nothing the prompt below does not.
			P.Txt(GroupName.Get().ToString(), CX, CY - 118.f, EDragonType::Eyebrow, Bronze, 0.5f, EDragonTextFx::None);
			P.Txt(ActionName.Get().ToString(), CX, CY - 94.f, EDragonType::H2, Frost, 0.5f, EDragonTextFx::None);

			// The 5 s ring around a still knot: the arc that is left is the time that is left.
			const float RingR = 34.f;
			const float RingY = CY + 6.f;
			const float Left01 = FMath::Clamp(1.f - (float)((DragonUINow() - StartedAt.Get(0.0)) / CaptureSeconds), 0.f, 1.f);
			P.Ring(CX, RingY, RingR, FDragonUIStyle::Color(EDragonColor::Hairline), 1.5f);
			if (Left01 > 0.f) P.Arc(CX, RingY, RingR, -UE_HALF_PI, -UE_HALF_PI + Left01 * UE_TWO_PI, Ember, 2.f);
			P.Knot(CX, RingY, 40.f, Bronze);

			const FString Press = Str(IsPad.Get(false) ? TEXT("ui.set.rebind.press_button") : TEXT("ui.set.rebind.press_key")).ToString();
			P.Txt(Press, CX, RingY + RingR + 16.f, EDragonType::BodyStrong, Frost, 0.5f, EDragonTextFx::None);
			P.Txt(Str(TEXT("ui.set.rebind.capture_hint")).ToString(), CX, RingY + RingR + 46.f, EDragonType::Small, Mist, 0.5f, EDragonTextFx::None);
			P.PopAlpha();
			return P.EndLayer();
		}

		// Clicks under an open capture belong to the capture (the preprocessor takes the button);
		// anything that still arrives must not reach the rows beneath.
		virtual FReply OnMouseButtonDown(const FGeometry&, const FPointerEvent&) override { return FReply::Handled(); }

	private:
		TAttribute<bool> IsOpen;
		TAttribute<FText> ActionName;
		TAttribute<FText> SlotName;
		TAttribute<FText> GroupName;
		TAttribute<bool> IsPad;
		TAttribute<double> StartedAt;
		FDragonTween FadeT;
		bool bWasOpen = false;
	};

	/**
	 * The reference as one focusable card, so a pad can scroll down to it and F1 (ControlsRef) can
	 * land on it. Focus shows the one Ember diamond and a BronzeDim frame.
	 */
	class SDragonFocusCard : public SCompoundWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonFocusCard) {}
			SLATE_DEFAULT_SLOT(FArguments, Content)
			SLATE_EVENT(FSimpleDelegate, OnFocused)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			OnFocused = InArgs._OnFocused;
			FocusT.Snap(0.f);
			ChildSlot
			.Padding(FMargin(0.f, 18.f, 0.f, 18.f))
			[
				InArgs._Content.Widget
			];
		}

		virtual bool SupportsKeyboardFocus() const override { return true; }

		virtual FReply OnFocusReceived(const FGeometry& MyGeometry, const FFocusEvent& InFocusEvent) override
		{
			FocusT.Play(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
			DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
			DragonWidgets::FocusSound(InFocusEvent);
			OnFocused.ExecuteIfBound();
			return FReply::Handled();
		}

		virtual void OnFocusLost(const FFocusEvent& InFocusEvent) override
		{
			FocusT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
			DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
		}

		virtual void OnMouseEnter(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			SCompoundWidget::OnMouseEnter(MyGeometry, MouseEvent);
			DragonWidgets::HoverFocus(SharedThis(this));
		}

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const float F = FocusT.Value();
			if (F > 0.f)
			{
				const float W = P.W(), H = P.H();
				const FLinearColor Edge = FDragonUIStyle::Color(EDragonColor::BronzeDim, F);
				P.Rect(0.f, 0.f, W, H, FDragonUIStyle::Color(EDragonColor::Bronze, 0.04f * F));
				P.Line(0.f, 0.5f, W, 0.5f, Edge);
				P.Line(0.f, H - 0.5f, W, H - 0.5f, Edge);
				P.Diamond(10.f, 32.f, 4.5f, FDragonUIStyle::Color(EDragonColor::Ember, F), true);
			}
			const int32 Painted = P.EndLayer();
			return FMath::Max(Painted, SCompoundWidget::OnPaint(Args, AllottedGeometry, MyCullingRect, OutDrawElements, Painted + 1, InWidgetStyle, bParentEnabled));
		}

	private:
		FSimpleDelegate OnFocused;
		FDragonTween FocusT;
	};

	/** A hairline that fades out to the right (section heads; never a hard stop). */
	class SDragonFadeLine : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonFadeLine) {}
		SLATE_END_ARGS()

		void Construct(const FArguments&) { SetCanTick(false); }
		virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(8.0, 1.0); }
		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const FLinearColor C = FDragonUIStyle::Color(EDragonColor::BronzeDim, 0.8f);
			P.RectH(0.f, 0.f, P.W(), 1.f, C, FDragonUIStyle::WithAlpha(C, 0.f));
			return P.EndLayer();
		}
	};

	/** One glyph of a reference line: an action's key on the shown device, or a fixed key (sticks, the mouse). */
	struct FRefGlyph
	{
		EDragonAction Action = EDragonAction::Count;
		FKey Key;
		SDragonGlyph::EModifier Mod = SDragonGlyph::EModifier::None;
	};

	FRefGlyph RefAction(EDragonAction Action, SDragonGlyph::EModifier Mod = SDragonGlyph::EModifier::None)
	{
		FRefGlyph Out;
		Out.Action = Action;
		Out.Mod = Mod;
		return Out;
	}

	FRefGlyph RefKey(const FKey& Key)
	{
		FRefGlyph Out;
		Out.Key = Key;
		return Out;
	}
}

// ------------------------------------------------------------------------------------------------
// Construction
// ------------------------------------------------------------------------------------------------

void SDragonRebindPanel::Construct(const FArguments& InArgs)
{
	Device = DragonWidgets::GlyphDevice();
	bRefClimbOnR2 = FDragonUISettings::Get().bPadClimbOnR2;

	SAssignNew(CaptureOverlay, SDragonCaptureOverlay)
		.IsOpen_Lambda([this]() { return IsCapturing(); })
		.ActionName_Lambda([this]() { return CaptureAction < EDragonAction::Count ? FDragonActions::Get().Label(CaptureAction) : FText::GetEmpty(); })
		.SlotName_Lambda([this]() { return Str(SlotKey(CaptureSlot)); })
		.GroupName_Lambda([this]()
		{
			if (CaptureAction >= EDragonAction::Count) return FText::GetEmpty();
			return FDragonStrings::Get(FName(*(FString(TEXT("ui.group.")) + FDragonActions::Get().Info(CaptureAction).Group.ToString())));
		})
		.IsPad_Lambda([this]() { return IsPadSlot(CaptureSlot); })
		.StartedAt_Lambda([this]() { return CaptureStartedAt; });

	// Column headings: the device being shown is Bronze, the other Faint, so the tab reads in the table too.
	auto Heading = [this](const TCHAR* Key, bool bPadColumn) -> TSharedRef<SWidget>
	{
		return SNew(SBox)
			.WidthOverride(CellW)
			.HAlign(HAlign_Center)
			[
				SNew(SDragonText)
				.Text(Str(Key))
				.Type(EDragonType::Eyebrow)
				.Color_Lambda([this, bPadColumn]() { return (Device == EUiInputDevice::Gamepad) == bPadColumn ? EDragonColor::Bronze : EDragonColor::Faint; })
			];
	};

	ChildSlot
	[
		SNew(SVerticalBox)
		+ SVerticalBox::Slot()
		.AutoHeight()
		.Padding(0.f, 2.f, AlsoSlot + ChipSlot, 4.f)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot()
			.AutoWidth()
			[
				SNew(SBox).WidthOverride(MarkW)
			]
			+ SHorizontalBox::Slot()
			.FillWidth(1.f)
			.VAlign(VAlign_Center)
			.Padding(4.f, 0.f, 16.f, 0.f)
			[
				SNew(SDragonText).Text(Str(TEXT("ui.set.rebind.col.action"))).Type(EDragonType::Eyebrow).Color(EDragonColor::Faint)
			]
			+ SHorizontalBox::Slot().AutoWidth()[ Heading(TEXT("ui.set.rebind.col.key"), false) ]
			+ SHorizontalBox::Slot().AutoWidth().Padding(CellGap, 0.f, 0.f, 0.f)[ Heading(TEXT("ui.set.rebind.col.alt"), false) ]
			+ SHorizontalBox::Slot().AutoWidth().Padding(CellGap, 0.f, 0.f, 0.f)[ Heading(TEXT("ui.set.rebind.col.pad"), true) ]
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		[
			SAssignNew(Table, SVerticalBox)
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		.HAlign(HAlign_Left)
		.Padding(LabelInset, 26.f, 0.f, 6.f)
		[
			SAssignNew(ResetAllButton, SDragonButton)
			.Text(Str(TEXT("ui.set.rebind.reset_all")))
			.Style(EDragonButtonStyle::Danger)
			.HoldSeconds(0.8f)
			.MinWidth(260.f)
			.OnClicked_Lambda([this]() { ResetAll(); })
			.OnFocused_Lambda([this]() { Describe(Str(TEXT("ui.set.rebind.reset_all.desc"))); })
		]
		+ SVerticalBox::Slot()
		.AutoHeight()
		.Padding(0.f, 22.f, 0.f, 0.f)
		[
			SAssignNew(Reference, SDragonFocusCard)
			.OnFocused_Lambda([this]() { Describe(Str(TEXT("ui.set.ref.desc"))); })
			[
				SNew(SVerticalBox)
				+ SVerticalBox::Slot()
				.AutoHeight()
				.Padding(LabelInset, 0.f, 0.f, 16.f)
				[
					SNew(SHorizontalBox)
					+ SHorizontalBox::Slot()
					.AutoWidth()
					.VAlign(VAlign_Center)
					[
						SNew(SDragonText).Text(Str(TEXT("ui.set.ref.title"))).Type(EDragonType::H3).Color(EDragonColor::Frost)
					]
					+ SHorizontalBox::Slot()
					.FillWidth(1.f)
					.VAlign(VAlign_Center)
					.Padding(16.f, 0.f, 0.f, 0.f)
					[
						SNew(SDragonFadeLine)
					]
				]
				+ SVerticalBox::Slot()
				.AutoHeight()
				[
					SNew(SHorizontalBox)
					+ SHorizontalBox::Slot()
					.FillWidth(1.f)
					.Padding(LabelInset, 0.f, 24.f, 0.f)
					[
						SNew(SVerticalBox)
						+ SVerticalBox::Slot().AutoHeight().Padding(0.f, 0.f, 0.f, 8.f)
						[
							SNew(SDragonText).Text(Str(TEXT("ui.set.ref.air"))).Type(EDragonType::Eyebrow).Color(EDragonColor::Bronze)
						]
						+ SVerticalBox::Slot().AutoHeight()
						[
							SAssignNew(ReferenceAir, SVerticalBox)
						]
					]
					+ SHorizontalBox::Slot()
					.FillWidth(1.f)
					.Padding(0.f, 0.f, 24.f, 0.f)
					[
						SNew(SVerticalBox)
						+ SVerticalBox::Slot().AutoHeight().Padding(0.f, 0.f, 0.f, 8.f)
						[
							SNew(SDragonText).Text(Str(TEXT("ui.set.ref.else"))).Type(EDragonType::Eyebrow).Color(EDragonColor::Bronze)
						]
						+ SVerticalBox::Slot().AutoHeight()
						[
							SAssignNew(ReferenceElse, SVerticalBox)
						]
					]
				]
			]
		]
	];

	Rebuild();
	RebuildReference();

	// Bound to this widget's lifetime (AddSP): a panel that has gone simply stops listening.
	FDragonActions::Get().OnBindingsChanged.AddSP(this, &SDragonRebindPanel::OnBindingsChanged);
	FDragonUISettings::OnChanged().AddSP(this, &SDragonRebindPanel::OnSettingsChanged);
}

void SDragonRebindPanel::Rebuild()
{
	Table->ClearChildren();
	BindRows.Reset();
	RowWidgets.Reset();
	const FDragonActions& Act = FDragonActions::Get();

	bool bFirstGroup = true;
	for (const TCHAR* Group : GroupOrder)
	{
		if (!IsShownGroup(Group)) continue;
		const FName GroupName(Group);
		bool bHeader = false;
		for (int32 i = 0; i < (int32)EDragonAction::Count; ++i)
		{
			const EDragonAction Action = (EDragonAction)i;
			const FDragonActionInfo& Info = Act.Info(Action);
			if (Info.Group != GroupName) continue;
			if (!bHeader)
			{
				bHeader = true;
				Table->AddSlot()
				.AutoHeight()
				.Padding(LabelInset, bFirstGroup ? 10.f : 26.f, 0.f, 4.f)
				[
					SNew(SHorizontalBox)
					+ SHorizontalBox::Slot()
					.AutoWidth()
					.VAlign(VAlign_Center)
					[
						SNew(SDragonText)
						.Text(FDragonStrings::Get(FName(*(FString(TEXT("ui.group.")) + Group))))
						.Type(EDragonType::Eyebrow)
						.Color(EDragonColor::Mist)
					]
					+ SHorizontalBox::Slot()
					.FillWidth(1.f)
					.VAlign(VAlign_Center)
					.Padding(14.f, 0.f, AlsoSlot + ChipSlot, 0.f)
					[
						SNew(SDragonFadeLine)
					]
				];
				bFirstGroup = false;
			}

			// Line the key columns up (see the file comment).
			const float RightPad = (HasAlsoCell(Action) ? 0.f : AlsoSlot) + (Info.bRebindable ? 0.f : ChipSlot - LockSlot);
			const bool bLocked = !Info.bRebindable;
			TSharedPtr<SDragonKeyBindRow> Row;
			Table->AddSlot()
			.AutoHeight()
			.Padding(0.f, 0.f, RightPad, 0.f)
			[
				SAssignNew(Row, SDragonKeyBindRow)
				.Action(Action)
				.OnCapture_Lambda([this](EDragonAction A, EDragonBindSlot S) { StartCapture(A, S); })
				.OnClear_Lambda([this](EDragonAction A, EDragonBindSlot S)
				{
					FDragonActions& Actions = FDragonActions::Get();
					if (Actions.Clear(A, S))
					{
						Actions.Save();
						SetStatus(WithAction(TEXT("ui.set.rebind.cleared"), A));
					}
					else
					{
						DragonWidgets::Sound(EUiSfx::Deny);
						SetStatus(WithAction(TEXT("ui.set.rebind.protected"), A));
					}
				})
				.OnReset_Lambda([this](EDragonAction A)
				{
					FDragonActions& Actions = FDragonActions::Get();
					Actions.ResetAction(A);
					Actions.Save();
					SetStatus(WithAction(TEXT("ui.set.rebind.reset_one"), A));
				})
				.OnFocused_Lambda([this, bLocked]()
				{
					Describe(bLocked ? Str(TEXT("ui.set.rebind.locked.desc"))
						: FText::FromString(FDragonGlyphDecorator::MarkupActions(Str(TEXT("ui.set.rebind.desc")).ToString())));
				})
			];
			BindRows.Add(Row);
			RowWidgets.Add(Row);
		}
	}
}

// ------------------------------------------------------------------------------------------------
// The generated reference
// ------------------------------------------------------------------------------------------------

void SDragonRebindPanel::RebuildReference()
{
	if (!ReferenceAir.IsValid() || !ReferenceElse.IsValid()) return;
	ReferenceAir->ClearChildren();
	ReferenceElse->ClearChildren();

	const FDragonActions& Act = FDragonActions::Get();
	const FDragonUISettings& S = FDragonUISettings::Get();
	const bool bPad = Device == EUiInputDevice::Gamepad;
	bRefClimbOnR2 = S.bPadClimbOnR2;
	using EA = EDragonAction;
	using EM = SDragonGlyph::EModifier;

	auto Entry = [&](const TSharedPtr<SVerticalBox>& Column, const TCHAR* LabelKey, std::initializer_list<FRefGlyph> Glyphs)
	{
		// A line shows only when every key in it exists on this device (Faster has no pad button:
		// the pad flies with the stick, which has its own line).
		for (const FRefGlyph& Gl : Glyphs)
		{
			if (Gl.Action != EA::Count && !Act.PrimaryKey(Gl.Action, Device).IsValid()) return;
		}
		TSharedRef<SHorizontalBox> Caps = SNew(SHorizontalBox);
		int32 n = 0;
		for (const FRefGlyph& Gl : Glyphs)
		{
			Caps->AddSlot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			.Padding(n++ == 0 ? 0.f : 6.f, 0.f, 0.f, 0.f)
			[
				SNew(SDragonGlyph)
				.bUseAction(Gl.Action != EA::Count)
				.Action(Gl.Action)
				.Key(Gl.Key)
				.Px(RefGlyphPx)
				.Modifier(Gl.Mod)
				.bForceDevice(true)
				.Device(Device)
			];
		}
		Column->AddSlot()
		.AutoHeight()
		.Padding(0.f, 4.f)
		[
			SNew(SHorizontalBox)
			+ SHorizontalBox::Slot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			[
				SNew(SBox)
				.MinDesiredWidth(176.f)
				.MinDesiredHeight(34.f)
				.VAlign(VAlign_Center)
				[
					Caps
				]
			]
			+ SHorizontalBox::Slot()
			.FillWidth(1.f)
			.VAlign(VAlign_Center)
			.Padding(10.f, 0.f, 0.f, 0.f)
			[
				SNew(SDragonText).Text(Str(LabelKey)).Type(EDragonType::Body).Color(EDragonColor::Mist).AutoWrap(true)
			]
		];
	};

	// Sticks follow the swap setting; triggers follow "Climb on the right trigger" (ADragonPawn).
	const FKey FlyStick = S.bSouthpaw ? EKeys::Gamepad_Right2D : EKeys::Gamepad_Left2D;
	const FKey LookStick = S.bSouthpaw ? EKeys::Gamepad_Left2D : EKeys::Gamepad_Right2D;
	const FKey ClimbTrigger = S.bPadClimbOnR2 ? EKeys::Gamepad_RightTrigger : EKeys::Gamepad_LeftTrigger;
	const FKey SinkTrigger = S.bPadClimbOnR2 ? EKeys::Gamepad_LeftTrigger : EKeys::Gamepad_RightTrigger;

	// --- In the air ------------------------------------------------------------------------------
	if (bPad)
	{
		Entry(ReferenceAir, TEXT("ui.set.ref.fly"), { RefKey(FlyStick) });
		Entry(ReferenceAir, TEXT("ui.set.ref.climb"), { RefKey(ClimbTrigger), RefKey(SinkTrigger) });
	}
	else
	{
		Entry(ReferenceAir, TEXT("ui.set.ref.speed"), { RefAction(EA::Faster), RefAction(EA::Slower) });
		Entry(ReferenceAir, TEXT("ui.set.ref.turn"), { RefAction(EA::TurnLeft), RefAction(EA::TurnRight) });
		Entry(ReferenceAir, TEXT("ui.set.ref.climb"), { RefAction(EA::Climb), RefAction(EA::Sink) });
		Entry(ReferenceAir, TEXT("ui.set.ref.zoom"), { RefAction(EA::Climb, EM::Double), RefAction(EA::Sink, EM::Double) });
	}
	Entry(ReferenceAir, TEXT("ui.set.ref.sprint"), { RefAction(EA::Sprint) });
	Entry(ReferenceAir, TEXT("ui.set.ref.burst"), { RefAction(EA::Burst) });
	Entry(ReferenceAir, TEXT("ui.set.ref.knife"), { RefAction(EA::KnifeLeft), RefAction(EA::KnifeRight) });
	Entry(ReferenceAir, TEXT("ui.set.ref.roll"), { RefAction(EA::KnifeLeft, EM::Double), RefAction(EA::KnifeRight, EM::Double) });
	Entry(ReferenceAir, TEXT("ui.set.ref.slip"), { RefAction(EA::StrafeLeft), RefAction(EA::StrafeRight) });
	Entry(ReferenceAir, TEXT("ui.set.ref.cruise"), { RefAction(EA::CruiseReset) });

	// --- Everything else -------------------------------------------------------------------------
	Entry(ReferenceElse, TEXT("ui.set.ref.look"), { RefKey(bPad ? LookStick : EKeys::Mouse2D) });
	Entry(ReferenceElse, TEXT("ui.set.ref.boom"), { RefAction(EA::BoomIn), RefAction(EA::BoomOut) });
	// With climb on the right trigger the pad has no spark button (ADragonPawn: fire stays on the keys).
	if (!(bPad && S.bPadClimbOnR2)) Entry(ReferenceElse, TEXT("ui.set.ref.spark"), { RefAction(EA::Fire) });
	Entry(ReferenceElse, TEXT("ui.set.ref.aim"), { RefAction(EA::Aim) });
	Entry(ReferenceElse, TEXT("ui.set.ref.land"), { RefAction(EA::Land, EM::Hold) });
	Entry(ReferenceElse, TEXT("ui.set.ref.takeoff"), { RefAction(EA::Climb) });
	Entry(ReferenceElse, TEXT("ui.set.ref.view"), { RefAction(EA::Recentre), RefAction(EA::FaceCamera) });
	Entry(ReferenceElse, TEXT("ui.set.ref.journey"), { RefAction(EA::Pause) });
	Entry(ReferenceElse, TEXT("ui.set.ref.chart"), { RefAction(EA::Chart) });
	Entry(ReferenceElse, TEXT("ui.set.ref.skytime"), { RefAction(EA::SkyTime) });
	Entry(ReferenceElse, TEXT("ui.set.ref.hud"), { RefAction(EA::HudCycle) });
	Entry(ReferenceElse, TEXT("ui.set.ref.glance"), { RefAction(EA::Glance) });
	Entry(ReferenceElse, TEXT("ui.set.ref.controls"), { RefAction(EA::ControlsRef) });
#if UE_BUILD_SHIPPING
	if (S.bF8Reports) Entry(ReferenceElse, TEXT("ui.set.ref.report"), { RefAction(EA::Report) });
#else
	Entry(ReferenceElse, TEXT("ui.set.ref.report"), { RefAction(EA::Report) });
#endif
}

// ------------------------------------------------------------------------------------------------
// Capture
// ------------------------------------------------------------------------------------------------

void SDragonRebindPanel::StartCapture(EDragonAction Action, EDragonBindSlot Slot)
{
	FDragonActions& Act = FDragonActions::Get();
	if (Action >= EDragonAction::Count || !Act.Info(Action).bRebindable)
	{
		DragonWidgets::Sound(EUiSfx::Deny);
		return;
	}
	if (IsCapturing()) Act.CancelCapture();

	// The cell keeps its place: focus comes back to it when the capture (or its conflict modal) ends.
	if (FSlateApplication::IsInitialized())
	{
		FSlateApplication& App = FSlateApplication::Get();
		PendingFocus = App.GetUserFocusedWidget(App.GetUserIndexForKeyboard());
	}
	CaptureAction = Action;
	CaptureSlot = Slot;
	CaptureStartedAt = DragonUINow();
	if (const TSharedPtr<SDragonKeyBindRow> Row = RowFor(Action)) Row->SetCapturing(Slot, true);

	const TWeakPtr<SDragonRebindPanel> Weak = StaticCastSharedRef<SDragonRebindPanel>(AsShared());
	Act.BeginCapture(IsPadSlot(Slot) ? EDragonDevices::Pad : EDragonDevices::KeyboardMouse,
		[Weak, Action, Slot](EDragonCaptureResult Result, FKey Key)
		{
			if (const TSharedPtr<SDragonRebindPanel> Panel = Weak.Pin()) Panel->OnCaptured(Action, Slot, Result, Key);
		},
		CaptureSeconds);
	UE_LOG(LogDragon, Log, TEXT("[UI] rebind: capture %s slot %d"), *FDragonActions::EnumToId(Action).ToString(), (int32)Slot);
}

void SDragonRebindPanel::OnCaptured(EDragonAction Action, EDragonBindSlot Slot, EDragonCaptureResult Result, FKey Key)
{
	CaptureAction = EDragonAction::Count;
	if (const TSharedPtr<SDragonKeyBindRow> Row = RowFor(Action)) Row->SetCapturing(Slot, false);
	FDragonActions& Act = FDragonActions::Get();

	switch (Result)
	{
	case EDragonCaptureResult::Cancelled:
		DragonWidgets::Sound(EUiSfx::Back);
		break;

	case EDragonCaptureResult::TimedOut:
		DragonWidgets::Sound(EUiSfx::Deny);
		SetStatus(Str(TEXT("ui.set.rebind.timeout")));
		break;

	case EDragonCaptureResult::Cleared:
		if (Act.Clear(Action, Slot))
		{
			Act.Save();
			DragonWidgets::Sound(EUiSfx::Back);
			SetStatus(WithAction(TEXT("ui.set.rebind.cleared"), Action));
		}
		else
		{
			// Pause, Chart and the menu keys can never be left without a key on a device.
			DragonWidgets::Sound(EUiSfx::Deny);
			SetStatus(WithAction(TEXT("ui.set.rebind.protected"), Action));
		}
		break;

	case EDragonCaptureResult::Captured:
	{
		if (Act.KeyInSlot(Action, Slot) == Key) break;   // the same key again: nothing to change
		if (Act.IsFlightAxisKey(Action, Key))
		{
			// L2 sinks and the sticks steer: flight reads them raw, so nothing else may ride on them.
			DragonWidgets::Sound(EUiSfx::Deny);
			SetStatus(WithActionAndKey(TEXT("ui.set.rebind.axis"), Action, Key));
			break;
		}
		const EDragonAction Other = Act.ConflictFor(Action, Key);
		if (Other == EDragonAction::Count)
		{
			if (Act.Bind(Action, Slot, Key))
			{
				Act.Save();
				DragonWidgets::Sound(EUiSfx::Accept);
				SetStatus(WithActionAndKey(TEXT("ui.set.rebind.bound"), Action, Key));
			}
			else
			{
				DragonWidgets::Sound(EUiSfx::Deny);
			}
			break;
		}
		if (!Act.Info(Other).bRebindable)
		{
			// A fixed menu key (Enter, Esc...) is never swapped away.
			DragonWidgets::Sound(EUiSfx::Deny);
			SetStatus(WithActionAndKey(TEXT("ui.set.rebind.fixed"), Other, Key));
			break;
		}

		// "[Q] is used by Knife edge left. Swap?" with the key as an inline glyph.
		FFormatNamedArguments A;
		A.Add(TEXT("key"), FText::FromString(FString::Printf(TEXT("<input key=\"%s\"/>"), *Key.GetFName().ToString())));
		A.Add(TEXT("action"), Act.Label(Other));
		FDragonModalSpec Spec;
		Spec.Id = FName(TEXT("rebind_conflict"));
		Spec.Title = Str(TEXT("ui.set.rebind.conflict.title"));
		Spec.Body = FDragonStrings::Format(TEXT("ui.set.rebind.conflict.body"), A);
		FDragonModalOption Swap;
		Swap.Label = Str(TEXT("ui.set.rebind.conflict.swap"));
		Swap.bDefault = true;
		FDragonModalOption Cancel;
		Cancel.Label = Str(TEXT("ui.set.modal.cancel"));
		Spec.Options = { Swap, Cancel };
		const TWeakPtr<SDragonRebindPanel> Weak = StaticCastSharedRef<SDragonRebindPanel>(AsShared());
		Spec.OnChoice = [Weak, Action, Slot, Key, Other](int32 Choice, bool)
		{
			const TSharedPtr<SDragonRebindPanel> Panel = Weak.Pin();
			if (!Panel.IsValid() || Choice != 0) return;
			FDragonActions& Actions = FDragonActions::Get();
			if (Actions.SwapWithConflict(Action, Slot, Key))
			{
				Actions.Save();
				DragonWidgets::Sound(EUiSfx::Accept);
				Panel->SetStatus(WithActionAndKey(TEXT("ui.set.rebind.bound"), Action, Key));
			}
			else
			{
				DragonWidgets::Sound(EUiSfx::Deny);
				Panel->SetStatus(WithAction(TEXT("ui.set.rebind.swap_failed"), Other));
			}
		};
		if (UDragonUISubsystem* UI = UDragonUISubsystem::Get(nullptr)) UI->ShowModal(Spec);
		break;
	}
	}
	// PendingFocus goes back to the cell from Tick, once no modal holds focus.
}

bool SDragonRebindPanel::IsCapturing() const
{
	return CaptureAction != EDragonAction::Count && FDragonActions::Get().IsCapturing();
}

// ------------------------------------------------------------------------------------------------
// Everything else
// ------------------------------------------------------------------------------------------------

void SDragonRebindPanel::ResetAll()
{
	FDragonActions& Act = FDragonActions::Get();
	if (IsCapturing()) Act.CancelCapture();
	Act.ResetAll();
	Act.Save();
	DragonWidgets::Sound(EUiSfx::Accept);
	SetStatus(Str(TEXT("ui.set.rebind.reset_all_done")));
	UE_LOG(LogDragon, Log, TEXT("[UI] rebind: every binding reset"));
}

void SDragonRebindPanel::SetStatus(const FText& Text)
{
	// The description line at the bottom of the pane: always in view, whatever the scroll.
	Describe(Text);
}

void SDragonRebindPanel::Describe(const FText& Text)
{
	if (OnDescribe) OnDescribe(Text);
}

void SDragonRebindPanel::OnBindingsChanged()
{
	// Glyph widths change with the key (a Space cap is wider than Q): re-measure, and the reference
	// may gain or lose lines (a key cleared on one device).
	for (const TSharedPtr<SDragonKeyBindRow>& Row : BindRows)
	{
		if (Row.IsValid()) Row->Refresh();
	}
	RebuildReference();
}

void SDragonRebindPanel::OnSettingsChanged(EDragonSettingsGroup Groups)
{
	if (!EnumHasAnyFlags(Groups, EDragonSettingsGroup::Controls | EDragonSettingsGroup::Data)) return;
	// The pad's triggers, the stick swap and the F8 line follow settings: rebuild only on a change
	// the reference shows (cheap anyway, but never every frame).
	RebuildReference();
}

TSharedPtr<SDragonKeyBindRow> SDragonRebindPanel::RowFor(EDragonAction Action) const
{
	for (const TSharedPtr<SDragonKeyBindRow>& Row : BindRows)
	{
		if (Row.IsValid() && Row->GetAction() == Action) return Row;
	}
	return nullptr;
}

TSharedPtr<SWidget> SDragonRebindPanel::GetInitialFocus() const
{
	for (const TSharedPtr<SDragonKeyBindRow>& Row : BindRows)
	{
		if (Row.IsValid() && FDragonActions::Get().Info(Row->GetAction()).bRebindable) return Row->GetFirstCell();
	}
	return ResetAllButton;
}

FNavigationReply SDragonRebindPanel::OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent)
{
	const EUINavigation Nav = InNavigationEvent.GetNavigationType();
	if (Nav != EUINavigation::Up && Nav != EUINavigation::Down) return SCompoundWidget::OnNavigation(MyGeometry, InNavigationEvent);
	const int32 User = InNavigationEvent.GetUserIndex();
	auto Shown = [](const TSharedPtr<SWidget>& W) { return W.IsValid() && W->GetVisibility().IsVisible() && W->SupportsKeyboardFocus(); };
	auto Has = [User](const TSharedPtr<SWidget>& W) { return W.IsValid() && (W->HasUserFocus(User).IsSet() || W->HasUserFocusedDescendants(User)); };

	// The vertical order: every shown row (by the cell in the focused column), Reset all, the reference.
	struct FStop { TSharedPtr<SDragonKeyBindRow> Row; TSharedPtr<SWidget> Single; };
	TArray<FStop> Stops;
	for (const TSharedPtr<SDragonKeyBindRow>& Row : BindRows)
	{
		if (Row.IsValid() && Row->GetVisibility().IsVisible() && Row->NumCells() > 0) Stops.Add({ Row, nullptr });
	}
	if (Shown(ResetAllButton)) Stops.Add({ nullptr, ResetAllButton });
	if (Shown(Reference)) Stops.Add({ nullptr, Reference });

	int32 At = INDEX_NONE, Column = 0;
	for (int32 i = 0; i < Stops.Num() && At == INDEX_NONE; ++i)
	{
		if (Stops[i].Row.IsValid())
		{
			for (int32 c = 0; c < Stops[i].Row->NumCells(); ++c)
			{
				if (Has(Stops[i].Row->GetCell(c))) { At = i; Column = c; break; }
			}
		}
		else if (Has(Stops[i].Single)) At = i;
	}
	if (At == INDEX_NONE) return SCompoundWidget::OnNavigation(MyGeometry, InNavigationEvent);

	const int32 Dir = Nav == EUINavigation::Down ? 1 : -1;
	for (int32 i = At + Dir; i >= 0 && i < Stops.Num(); i += Dir)
	{
		TSharedPtr<SWidget> Next = Stops[i].Single;
		if (Stops[i].Row.IsValid())
		{
			// the same column where the row has one, else its nearest cell
			for (int32 c = FMath::Min(Column, Stops[i].Row->NumCells() - 1); c >= 0 && !Next.IsValid(); --c)
			{
				const TSharedPtr<SWidget> Cell = Stops[i].Row->GetCell(c);
				if (Shown(Cell)) Next = Cell;
			}
		}
		if (Next.IsValid()) return FNavigationReply::Explicit(Next);
	}
	// Past either end: the pane's scroll box moves on to the rows above or below the table.
	return SCompoundWidget::OnNavigation(MyGeometry, InNavigationEvent);
}

void SDragonRebindPanel::GetNavTargets(TArray<TSharedRef<SWidget>>& Out) const
{
	if (const TSharedPtr<SWidget> First = GetInitialFocus()) Out.Add(First.ToSharedRef());
	if (ResetAllButton.IsValid()) Out.Add(ResetAllButton.ToSharedRef());
	if (Reference.IsValid()) Out.Add(Reference.ToSharedRef());
}

bool SDragonRebindPanel::HandleMenuAction(EDragonAction Action)
{
	if (IsCapturing()) return true;
	if (Action == EDragonAction::MenuSubPrev || Action == EDragonAction::MenuSubNext)
	{
		SetDevice(Device == EUiInputDevice::Gamepad ? EUiInputDevice::KeyboardMouse : EUiInputDevice::Gamepad);
		DragonWidgets::Sound(EUiSfx::Tab);
		return true;
	}
	return false;
}

void SDragonRebindPanel::SetDevice(EUiInputDevice InDevice)
{
	if (Device == InDevice) return;
	Device = InDevice;
	RebuildReference();
}

void SDragonRebindPanel::Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime)
{
	SCompoundWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
	if (!PendingFocus.IsValid() || IsCapturing()) return;
	const UDragonUISubsystem* UI = UDragonUISubsystem::Get(nullptr);
	if (UI && UI->IsModalOpen()) return;
	// After the capture or its conflict modal: the cell that started it has focus again, so a pad
	// player continues down the table from where they were.
	FocusUser(PendingFocus.Pin());
	PendingFocus.Reset();
}
