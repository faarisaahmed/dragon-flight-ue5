#include "UI/Widgets/DragonWidgetCommon.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "UI/DragonInput.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUISound.h"
#include "UI/DragonUIStyle.h"
#include "Engine/Engine.h"
#include "Engine/GameViewportClient.h"
#include "Engine/World.h"
#include "Fonts/FontMeasure.h"
#include "Framework/Application/IInputProcessor.h"
#include "Framework/Application/SlateApplication.h"
#include "HAL/PlatformTime.h"
#include "Rendering/SlateRenderer.h"
#include "Types/SlateEnums.h"
#include "Types/WidgetActiveTimerDelegate.h"

namespace
{
	/**
	 * Which keys are held right now. Slate events carry Shift/Ctrl/Alt but not "is X held", and the
	 * player controller sees nothing while a screen has UIOnly input, so the fine-step modifier
	 * (MenuSecondary: X / pad X) is tracked here. Observes only: it never consumes an event.
	 */
	class FDragonHeldKeys : public IInputProcessor
	{
	public:
		virtual void Tick(const float DeltaTime, FSlateApplication& SlateApp, TSharedRef<ICursor> Cursor) override {}
		virtual bool HandleKeyDownEvent(FSlateApplication& SlateApp, const FKeyEvent& InKeyEvent) override
		{
			Held.Add(InKeyEvent.GetKey());
			return false;
		}
		virtual bool HandleKeyUpEvent(FSlateApplication& SlateApp, const FKeyEvent& InKeyEvent) override
		{
			Held.Remove(InKeyEvent.GetKey());
			return false;
		}
		virtual const TCHAR* GetDebugName() const override { return TEXT("DragonHeldKeys"); }

		TSet<FKey> Held;
	};

	TSharedPtr<FDragonHeldKeys> GHeldKeys;

	void EnsureHeldKeys()
	{
		if (GHeldKeys.IsValid() || !FSlateApplication::IsInitialized()) return;
		GHeldKeys = MakeShared<FDragonHeldKeys>();
		// Appended after the input preprocessor (index 0), so a rebind capture still swallows its key first.
		FSlateApplication::Get().RegisterInputPreProcessor(GHeldKeys);
	}

	EUiInputDevice ActualDevice()
	{
		const FDragonInputPreprocessor* P = FDragonInputPreprocessor::Get();
		return P ? P->GetDevice() : EUiInputDevice::KeyboardMouse;
	}

	const FName NAME_EditableText(TEXT("SEditableText"));
}

namespace DragonWidgets
{
	void HoverFocus(const TSharedRef<SWidget>& Widget)
	{
		EnsureHeldKeys();
		if (!FSlateApplication::IsInitialized()) return;
		// A pad user's focus never follows a pointer that merely rests on a row.
		if (ActualDevice() != EUiInputDevice::KeyboardMouse) return;
		if (!Widget->SupportsKeyboardFocus() || !Widget->GetVisibility().IsVisible()) return;
		FSlateApplication& App = FSlateApplication::Get();
		// Never steal focus in the middle of a drag (a slider being moved past other rows).
		if (App.HasAnyMouseCaptor()) return;
		const int32 User = App.GetUserIndexForKeyboard();
		const TSharedPtr<SWidget> Current = App.GetUserFocusedWidget(User);
		if (Current.Get() == &Widget.Get()) return;
		// Typing wins: brushing the pointer over another row must not end a save-name edit.
		if (Current.IsValid() && Current->GetType() == NAME_EditableText) return;
		App.SetUserFocus(User, Widget, EFocusCause::Mouse);
	}

	void Sound(EUiSfx Sfx)
	{
		if (Sfx >= EUiSfx::Count) return;
		// DragonUISfx limits each preset too; this keeps a sweep across a list from queueing at all.
		static double LastAt[(int32)EUiSfx::Count] = {};
		const double Now = FPlatformTime::Seconds();
		double& Last = LastAt[(int32)Sfx];
		if (Now - Last < 0.04) return;
		Last = Now;
		const UObject* Ctx = (GEngine && GEngine->GameViewport) ? static_cast<const UObject*>(GEngine->GameViewport->GetWorld()) : nullptr;
		DragonUISfx::Play(Ctx, Sfx);
	}

	void FocusSound(const FFocusEvent& Event)
	{
		EnsureHeldKeys();
		// Only focus the player moved makes a sound: a screen placing initial focus is silent.
		const EFocusCause Cause = Event.GetCause();
		if (Cause == EFocusCause::Navigation || Cause == EFocusCause::Mouse) Sound(EUiSfx::Focus);
	}

	bool IsAccept(const FKeyEvent& Event)
	{
		EnsureHeldKeys();
		const FKey Key = Event.GetKey();
		const FDragonActions& Act = FDragonActions::Get();
		if (Key.IsGamepadKey())
		{
			// "Confirm: Circle" swaps the two face buttons for menus only.
			const bool bCircle = FDragonUISettings::Get().bConfirmCircle;
			return Act.Matches(Key, bCircle ? EDragonAction::MenuBack : EDragonAction::MenuAccept, EDragonDevices::Pad);
		}
		return Act.Matches(Key, EDragonAction::MenuAccept, EDragonDevices::KeyboardMouse);
	}

	bool IsBack(const FKeyEvent& Event)
	{
		const FKey Key = Event.GetKey();
		const FDragonActions& Act = FDragonActions::Get();
		if (Key.IsGamepadKey())
		{
			const bool bCircle = FDragonUISettings::Get().bConfirmCircle;
			return Act.Matches(Key, bCircle ? EDragonAction::MenuAccept : EDragonAction::MenuBack, EDragonDevices::Pad);
		}
		return Act.Matches(Key, EDragonAction::MenuBack, EDragonDevices::KeyboardMouse);
	}

	bool IsFineModifierDown()
	{
		EnsureHeldKeys();
		if (!FSlateApplication::IsInitialized()) return false;
		// Shift is the keyboard habit for fine steps; X / pad X is the documented binding.
		if (FSlateApplication::Get().GetModifierKeys().IsShiftDown()) return true;
		if (!GHeldKeys.IsValid()) return false;
		const FDragonActions& Act = FDragonActions::Get();
		for (const FKey& K : GHeldKeys->Held)
		{
			if (Act.Matches(K, EDragonAction::MenuSecondary)) return true;
		}
		return false;
	}

	EUiInputDevice GlyphDevice()
	{
		const FDragonInputPreprocessor* P = FDragonInputPreprocessor::Get();
		return P ? P->GetGlyphDevice() : EUiInputDevice::KeyboardMouse;
	}

	bool HasUserFocus(const SWidget& Widget)
	{
		if (!FSlateApplication::IsInitialized()) return false;
		FSlateApplication& App = FSlateApplication::Get();
		return App.GetUserFocusedWidget(App.GetUserIndexForKeyboard()).Get() == &Widget;
	}

	void DropMouseCapture(const SWidget& Widget)
	{
		if (!Widget.HasMouseCapture() || !FSlateApplication::IsInitialized()) return;
		FSlateApplication::Get().ReleaseAllPointerCapture();
	}

	void Animate(SWidget& Widget, float Seconds)
	{
		EnsureHeldKeys();
		const double Until = FPlatformTime::Seconds() + FMath::Max(Seconds, 0.f) + 0.05;
		const TWeakPtr<SWidget> Weak = Widget.AsShared();
		Widget.RegisterActiveTimer(0.f, FWidgetActiveTimerDelegate::CreateLambda([Weak, Until](double, float) -> EActiveTimerReturnType
		{
			const TSharedPtr<SWidget> Pinned = Weak.Pin();
			if (!Pinned.IsValid()) return EActiveTimerReturnType::Stop;
			Pinned->Invalidate(EInvalidateWidgetReason::Paint);
			return FPlatformTime::Seconds() < Until ? EActiveTimerReturnType::Continue : EActiveTimerReturnType::Stop;
		}));
	}

	FSlateFontInfo PainterFont(EDragonType Type, float PxOverride)
	{
		const bool bInstrument = Type == EDragonType::Numeral || Type == EDragonType::NumeralXL;
		return FDragonUIStyle::Font(Type, PxOverride, bInstrument);
	}

	FVector2D MeasureFont(const FString& S, const FSlateFontInfo& Font)
	{
		if (S.IsEmpty()) return FVector2D(0.0, 0.0);
		if (!FSlateApplication::IsInitialized())
		{
			// Commandlets and early start-up: a rough guess beats a crash (points -> px is x 4/3).
			const float Px = Font.Size / 0.75f;
			return FVector2D(S.Len() * Px * 0.55f, Px * 1.25f);
		}
		const TSharedRef<FSlateFontMeasure> Measure = FSlateApplication::Get().GetRenderer()->GetFontMeasureService();
		return Measure->Measure(S, Font);
	}

	FVector2D Measure(const FString& S, EDragonType Type, float PxOverride)
	{
		// The size the painter draws it at: tracked type (Eyebrow, Micro, MenuItem) is set a glyph at a
		// time with the painter's own spacing, wider than Slate's LetterSpacing measure (round 2, item 2).
		const FString Cs = FDragonUIStyle::Cased(Type, S);
		const FSlateFontInfo Font = PainterFont(Type, PxOverride);
		FVector2D Sz = MeasureFont(Cs, Font);
		if (Font.LetterSpacing != 0) Sz.X = FDragonPainter::TextWidth(Cs, Font);
		return Sz;
	}

	FText Str(const TCHAR* Key)
	{
		return FDragonStrings::Get(FName(Key));
	}

	float HeaderRuleWidth(const FText& Heading)
	{
		// The rule underlines the heading and runs a little past it: a 320 px centred-knot rule under a
		// short left-aligned H1 left an orphan knot in mid-air (round 1, item 7).
		// (STextBlock sets the H1, with Slate's own tracking: measured the way Slate draws it.)
		return FMath::Max(160.f, (float)MeasureFont(Heading.ToString(), PainterFont(EDragonType::H1)).X + 48.f);
	}
}
