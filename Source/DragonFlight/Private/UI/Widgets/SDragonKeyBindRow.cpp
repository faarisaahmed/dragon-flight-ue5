#include "UI/Widgets/SDragonKeyBindRow.h"
#include "DragonFlight.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUIStyle.h"
#include "UI/Widgets/DragonWidgetCommon.h"
#include "UI/Widgets/SDragonButton.h"
#include "UI/Widgets/SDragonText.h"
#include "Input/Events.h"
#include "Input/NavigationReply.h"
#include "Input/Reply.h"
#include "Widgets/Layout/SBox.h"
#include "Widgets/SBoxPanel.h"
#include "Widgets/SLeafWidget.h"

namespace
{
	constexpr float RowH = 52.f;
	constexpr float CellW = 132.f;
	constexpr float AlsoW = 128.f;
	constexpr float CellH = 36.f;
	constexpr float CellGlyphPx = 26.f;     // round 2, item 16: 24 px caps read small beside 18 px labels

	/** Would clearing Slot leave a protected action (Pause, Chart, menu keys) without a key on that device? */
	bool IsLastProtectedKey(EDragonAction Action, EDragonBindSlot Slot)
	{
		const FDragonActions& Act = FDragonActions::Get();
		if (!Act.Info(Action).bProtected) return false;
		if (!Act.KeyInSlot(Action, Slot).IsValid()) return false;
		const FDragonBinding& B = Act.Binding(Action);
		const bool bPad = Slot == EDragonBindSlot::Pad0 || Slot == EDragonBindSlot::Pad1;
		int32 Count = 0;
		if (bPad) { for (const FKey& K : B.Pad) if (K.IsValid()) ++Count; }
		else { for (const FKey& K : B.Kbm) if (K.IsValid()) ++Count; }
		return Count <= 1;
	}

	/**
	 * One key slot of a row: focusable on its own, Left/Right to its neighbours, Accept captures,
	 * MenuSecondary clears, MenuTertiary resets the action. Painted, so capture can pulse.
	 */
	class SDragonBindCell : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonBindCell) : _Width(CellW), _bAlso(false), _bLocked(false) {}
			SLATE_ARGUMENT(EDragonAction, Action)
			SLATE_ARGUMENT(EDragonBindSlot, BindSlot)
			SLATE_ARGUMENT(float, Width)
			SLATE_ARGUMENT(bool, bAlso)
			SLATE_ARGUMENT(bool, bLocked)
			SLATE_ATTRIBUTE(bool, IsCapturing)
			SLATE_EVENT(FSimpleDelegate, OnAccept)
			SLATE_EVENT(FSimpleDelegate, OnClear)
			SLATE_EVENT(FSimpleDelegate, OnReset)
			SLATE_EVENT(FSimpleDelegate, OnFocused)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			Action = InArgs._Action;
			Slot = InArgs._BindSlot;
			Width = InArgs._Width;
			bAlso = InArgs._bAlso;
			bLocked = InArgs._bLocked;
			IsCapturing = InArgs._IsCapturing;
			OnAccept = InArgs._OnAccept;
			OnClear = InArgs._OnClear;
			OnReset = InArgs._OnReset;
			OnFocused = InArgs._OnFocused;
			FocusT.Snap(0.f);
		}

		TWeakPtr<SWidget> Prev;
		TWeakPtr<SWidget> Next;

		virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(Width, CellH); }
		virtual bool SupportsKeyboardFocus() const override { return true; }

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			const float W = P.W(), H = P.H();
			const float F = FocusT.Value();
			const bool bCapturing = IsCapturing.Get(false);
			const FLinearColor Mist = FDragonUIStyle::Color(EDragonColor::Mist);
			const FLinearColor Frost = FDragonUIStyle::Color(EDragonColor::Frost);
			const FLinearColor Faint = FDragonUIStyle::Color(EDragonColor::Faint);
			const FLinearColor Bronze = FDragonUIStyle::Color(EDragonColor::Bronze);
			const FLinearColor Ember = FDragonUIStyle::Color(EDragonColor::Ember);
			const FKey Key = FDragonActions::Get().KeyInSlot(Action, Slot);

			if (bAlso)
			{
				// "also: K": a third keyboard key, quiet unless focused.
				const FString Also = DragonWidgets::Str(TEXT("ui.w.also")).ToString();
				const FVector2D AS = P.Measure(Also, EDragonType::Small);
				const FLinearColor C = FMath::Lerp(Faint, Mist, F);
				P.Txt(Also, 6.f, (H - (float)AS.Y) * 0.5f, EDragonType::Small, C, 0.f, EDragonTextFx::None);
				const float GX = 6.f + (float)AS.X + 8.f;
				if (bCapturing) P.Txt(DragonWidgets::Str(TEXT("ui.w.capturing")).ToString(), GX, (H - (float)AS.Y) * 0.5f, EDragonType::Small, Ember, 0.f, EDragonTextFx::None);
				else P.GlyphKey(Key, GX, (H - 20.f) * 0.5f, 20.f, bLocked ? Faint : C);
				if (F > 0.f) P.Line(6.f, H - 2.f, W - 6.f, H - 2.f, FDragonUIStyle::WithAlpha(Bronze, F));
				return P.EndLayer();
			}

			// Face: lifts toward bronze with focus; the frame turns Ember and pulses while capturing.
			P.Rect(0.f, 0.f, W, H, FMath::Lerp(FLinearColor(1.f, 1.f, 1.f, 0.03f), FDragonUIStyle::WithAlpha(Bronze, 0.12f), F));
			FLinearColor Edge = FMath::Lerp(FDragonUIStyle::Color(EDragonColor::Hairline), Bronze, F);
			if (bCapturing)
			{
				const float Pulse = FDragonUIStyle::IsReducedMotion() ? 1.f : 0.55f + 0.45f * DragonEase::Breathe(DragonUINow(), 1.2f);
				Edge = FDragonUIStyle::WithAlpha(Ember, Pulse);
			}
			P.Line(0.f, 0.5f, W, 0.5f, Edge);
			P.Line(0.f, H - 0.5f, W, H - 0.5f, Edge);
			P.Line(0.5f, 0.f, 0.5f, H, Edge);
			P.Line(W - 0.5f, 0.f, W - 0.5f, H, Edge);

			P.NextLayer();
			if (bCapturing)
			{
				const FString Wait = DragonWidgets::Str(TEXT("ui.w.capturing")).ToString();
				const FVector2D WS = P.Measure(Wait, EDragonType::Small);
				P.Txt(Wait, W * 0.5f, (H - (float)WS.Y) * 0.5f, EDragonType::Small, Ember, 0.5f, EDragonTextFx::None);
			}
			else
			{
				const FLinearColor C = bLocked ? Faint : FMath::Lerp(Mist, Frost, F);
				P.GlyphKey(Key, W * 0.5f, (H - CellGlyphPx) * 0.5f, CellGlyphPx, C, 0.5f);
			}
			return P.EndLayer();
		}

		virtual FReply OnKeyDown(const FGeometry& MyGeometry, const FKeyEvent& InKeyEvent) override
		{
			if (InKeyEvent.IsRepeat()) return FReply::Unhandled();
			const FDragonActions& Act = FDragonActions::Get();
			const FKey K = InKeyEvent.GetKey();
			if (DragonWidgets::IsAccept(InKeyEvent))
			{
				if (bLocked) { DragonWidgets::Sound(EUiSfx::Deny); return FReply::Handled(); }
				DragonWidgets::Sound(EUiSfx::Accept);
				OnAccept.ExecuteIfBound();
				return FReply::Handled();
			}
			if (Act.Matches(K, EDragonAction::MenuSecondary))
			{
				Clear();
				return FReply::Handled();
			}
			if (Act.Matches(K, EDragonAction::MenuTertiary))
			{
				OnReset.ExecuteIfBound();
				return FReply::Handled();
			}
			return FReply::Unhandled();
		}

		virtual FNavigationReply OnNavigation(const FGeometry& MyGeometry, const FNavigationEvent& InNavigationEvent) override
		{
			const EUINavigation Nav = InNavigationEvent.GetNavigationType();
			if (Nav == EUINavigation::Left || Nav == EUINavigation::Right)
			{
				// Sideways stays inside the row: the next cell, or nowhere at the ends.
				const TSharedPtr<SWidget> To = (Nav == EUINavigation::Left ? Prev : Next).Pin();
				return To.IsValid() ? FNavigationReply::Explicit(To) : FNavigationReply::Stop();
			}
			return SLeafWidget::OnNavigation(MyGeometry, InNavigationEvent);
		}

		virtual FReply OnMouseButtonDown(const FGeometry& MyGeometry, const FPointerEvent& MouseEvent) override
		{
			const FKey B = MouseEvent.GetEffectingButton();
			if (B == EKeys::LeftMouseButton)
			{
				if (bLocked) DragonWidgets::Sound(EUiSfx::Deny);
				else { DragonWidgets::Sound(EUiSfx::Accept); OnAccept.ExecuteIfBound(); }
				return FReply::Handled().SetUserFocus(SharedThis(this), EFocusCause::Mouse);
			}
			if (B == EKeys::RightMouseButton)
			{
				// Right click clears, the mouse twin of MenuSecondary.
				Clear();
				return FReply::Handled().SetUserFocus(SharedThis(this), EFocusCause::Mouse);
			}
			return FReply::Unhandled();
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
			DragonWidgets::FocusSound(InFocusEvent);
			OnFocused.ExecuteIfBound();
			return FReply::Handled();
		}

		virtual void OnFocusLost(const FFocusEvent& InFocusEvent) override
		{
			FocusT.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
			DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
		}

	private:
		void Clear()
		{
			// Refused on fixed rows and on a protected action's last key (Pause must stay reachable).
			if (bLocked || !FDragonActions::Get().KeyInSlot(Action, Slot).IsValid() || IsLastProtectedKey(Action, Slot))
			{
				DragonWidgets::Sound(EUiSfx::Deny);
				return;
			}
			DragonWidgets::Sound(EUiSfx::Back);
			OnClear.ExecuteIfBound();
		}

		EDragonAction Action = EDragonAction::Count;
		EDragonBindSlot Slot = EDragonBindSlot::Kbm0;
		float Width = CellW;
		bool bAlso = false;
		bool bLocked = false;
		TAttribute<bool> IsCapturing;
		FSimpleDelegate OnAccept, OnClear, OnReset, OnFocused;
		FDragonTween FocusT;
	};

	/** The row's focus mark (the one Ember diamond) and, on fixed rows, the small lock. */
	class SDragonRowMark : public SLeafWidget
	{
	public:
		SLATE_BEGIN_ARGS(SDragonRowMark) : _bLock(false) {}
			SLATE_ATTRIBUTE(bool, IsFocused)
			SLATE_ARGUMENT(bool, bLock)
		SLATE_END_ARGS()

		void Construct(const FArguments& InArgs)
		{
			IsFocused = InArgs._IsFocused;
			bLock = InArgs._bLock;
			T.Snap(0.f);
		}

		virtual FVector2D ComputeDesiredSize(float) const override { return FVector2D(bLock ? 28.f : 24.f, RowH); }

		virtual void Tick(const FGeometry& AllottedGeometry, const double InCurrentTime, const float InDeltaTime) override
		{
			SLeafWidget::Tick(AllottedGeometry, InCurrentTime, InDeltaTime);
			const bool bOn = IsFocused.Get(false);
			if (bOn != bWas)
			{
				bWas = bOn;
				if (bOn) T.Play(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
				else T.Reverse(FDragonUIStyle::Motion(EDragonMotion::Micro), false);
				DragonWidgets::Animate(*this, FDragonUIStyle::Motion(EDragonMotion::Micro));
			}
		}

		virtual int32 OnPaint(const FPaintArgs& Args, const FGeometry& AllottedGeometry, const FSlateRect& MyCullingRect,
			FSlateWindowElementList& OutDrawElements, int32 LayerId, const FWidgetStyle& InWidgetStyle, bool bParentEnabled) const override
		{
			FDragonPainter P(AllottedGeometry, MyCullingRect, OutDrawElements, LayerId, InWidgetStyle);
			if (bLock)
			{
				P.Icon(TEXT("lock.chain"), P.W() * 0.5f, P.H() * 0.5f, 16.f, FDragonUIStyle::Color(EDragonColor::Faint));
				return P.EndLayer();
			}
			const float A = T.Value();
			if (A > 0.f) P.Diamond(10.f, P.H() * 0.5f, 4.5f, FDragonUIStyle::Color(EDragonColor::Ember, A), true);
			return P.EndLayer();
		}

	private:
		TAttribute<bool> IsFocused;
		bool bLock = false;
		bool bWas = false;
		FDragonTween T;
	};
}

void SDragonKeyBindRow::Construct(const FArguments& InArgs)
{
	Action = InArgs._Action;
	OnCapture = InArgs._OnCapture;
	OnClear = InArgs._OnClear;
	OnReset = InArgs._OnReset;
	OnFocused = InArgs._OnFocused;

	const FDragonActions& Act = FDragonActions::Get();
	const bool bLocked = !Act.Info(Action).bRebindable;
	// The "also" cell only exists where bindings.json gives a third keyboard key (Sink: Ctrl, C, K).
	const bool bHasAlso = Act.DefaultBinding(Action).Kbm.Num() >= 3 || Act.KeyInSlot(Action, EDragonBindSlot::Kbm2).IsValid();

	auto ResetAction = [this]()
	{
		if (FDragonActions::Get().IsChanged(Action))
		{
			DragonWidgets::Sound(EUiSfx::Accept);
			OnReset.ExecuteIfBound(Action);
		}
		else
		{
			DragonWidgets::Sound(EUiSfx::Deny);
		}
	};

	auto MakeCell = [this, bLocked, ResetAction](EDragonBindSlot Slot, float W, bool bAlso) -> TSharedRef<SDragonBindCell>
	{
		return SNew(SDragonBindCell)
			.Action(Action)
			.BindSlot(Slot)
			.Width(W)
			.bAlso(bAlso)
			.bLocked(bLocked)
			.IsCapturing_Lambda([this, Slot]() { return CapturingSlot == (int32)Slot; })
			.OnAccept_Lambda([this, Slot]() { OnCapture.ExecuteIfBound(Action, Slot); })
			.OnClear_Lambda([this, Slot]() { OnClear.ExecuteIfBound(Action, Slot); })
			.OnReset_Lambda(ResetAction)
			.OnFocused_Lambda([this]() { OnFocused.ExecuteIfBound(); });
	};

	TArray<TSharedRef<SDragonBindCell>> Made;
	Made.Add(MakeCell(EDragonBindSlot::Kbm0, CellW, false));
	Made.Add(MakeCell(EDragonBindSlot::Kbm1, CellW, false));
	Made.Add(MakeCell(EDragonBindSlot::Pad0, CellW, false));
	if (bHasAlso) Made.Add(MakeCell(EDragonBindSlot::Kbm2, AlsoW, true));
	for (int32 i = 0; i < Made.Num(); ++i)
	{
		if (i > 0) Made[i]->Prev = Made[i - 1];
		if (i + 1 < Made.Num()) Made[i]->Next = Made[i + 1];
		Cells.Add(Made[i]);
	}

	TSharedRef<SHorizontalBox> Box = SNew(SHorizontalBox)
		+ SHorizontalBox::Slot()
		.AutoWidth()
		.VAlign(VAlign_Center)
		[
			SNew(SDragonRowMark).IsFocused_Lambda([this]() { return HasFocusedDescendants(); })
		]
		+ SHorizontalBox::Slot()
		.FillWidth(1.f)
		.VAlign(VAlign_Center)
		.Padding(4.f, 0.f, 16.f, 0.f)
		[
			SNew(SDragonText)
			.Text(Act.Label(Action))
			.Type(EDragonType::Body)
			.Color_Lambda([this]() { return HasFocusedDescendants() ? EDragonColor::Frost : EDragonColor::Mist; })
		];
	for (int32 i = 0; i < Made.Num(); ++i)
	{
		Box->AddSlot()
			.AutoWidth()
			.VAlign(VAlign_Center)
			.Padding(i == 0 ? 0.f : 8.f, 0.f, 0.f, 0.f)
			[
				Made[i]
			];
	}
	// The Reset chip appears only on a changed row; fixed rows show a lock instead.
	Box->AddSlot()
		.AutoWidth()
		.VAlign(VAlign_Center)
		.Padding(12.f, 0.f, 0.f, 0.f)
		[
			bLocked
			? StaticCastSharedRef<SWidget>(SNew(SDragonRowMark).bLock(true))
			: StaticCastSharedRef<SWidget>(SNew(SBox)
				.MinDesiredWidth(84.f)
				.HAlign(HAlign_Right)
				[
					SNew(SDragonButton)
					.Style(EDragonButtonStyle::Chip)
					.Text(DragonWidgets::Str(TEXT("ui.w.reset")))
					.Visibility_Lambda([this]() { return FDragonActions::Get().IsChanged(Action) ? EVisibility::Visible : EVisibility::Hidden; })
					.OnClicked_Lambda(ResetAction)
				])
		];

	ChildSlot
	[
		SNew(SBox)
		.HeightOverride(RowH)
		[
			Box
		]
	];
}

TSharedPtr<SWidget> SDragonKeyBindRow::GetFirstCell() const
{
	return Cells.Num() ? Cells[0] : TSharedPtr<SWidget>();
}

void SDragonKeyBindRow::SetCapturing(EDragonBindSlot Slot, bool bOn)
{
	CapturingSlot = bOn ? (int32)Slot : -1;
	for (const TSharedPtr<SWidget>& C : Cells)
	{
		if (!C.IsValid()) continue;
		C->Invalidate(EInvalidateWidgetReason::Paint);
		// The pulse runs for as long as a capture can (FDragonActions times out after 5 s).
		if (bOn) DragonWidgets::Animate(*C, 5.5f);
	}
}

void SDragonKeyBindRow::Refresh()
{
	// Keys are read live when painted; a new key can change a glyph's width, so re-measure.
	for (const TSharedPtr<SWidget>& C : Cells)
	{
		if (C.IsValid()) C->Invalidate(EInvalidateWidgetReason::Layout);
	}
}
