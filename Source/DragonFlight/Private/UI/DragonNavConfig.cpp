#include "UI/DragonInput.h"
#include "DragonFlight.h"
#include "UI/DragonUISettings.h"
#include "CoreGlobals.h"
#include "Framework/Application/SlateApplication.h"
#include "HAL/PlatformTime.h"
#include "Types/SlateEnums.h"

// FDragonNavConfig (SYS_UI §12.4, IMPL_M1C §2.2): Slate's focus navigation driven by the menu
// actions, so the menus move with the same keys the Controls page shows (arrows, WASD, D-pad, left
// stick) and Accept/Back follow MenuAccept/MenuBack, including the Circle-confirm swap.

namespace
{
	/** First repeat of a held direction, then the steady rate (SYS_UI §12.4). */
	constexpr float RepeatDelayS = 0.35f;
	constexpr float RepeatEveryS = 0.09f;

	/**
	 * Keys that type or edit text. While a text field has focus they belong to it: W must type a
	 * w, not move focus up. The arrows, Enter, Esc, Tab and the F keys keep their menu meaning
	 * (a single-line field does not use Up/Down, and handles Left/Right itself before navigation).
	 */
	bool IsTextKey(const FKey& Key)
	{
		if (!Key.IsValid() || Key.IsGamepadKey() || Key.IsMouseButton() || Key.IsAnalog()) return false;
		if (Key == EKeys::Up || Key == EKeys::Down || Key == EKeys::Left || Key == EKeys::Right) return false;
		if (Key == EKeys::Enter || Key == EKeys::Escape || Key == EKeys::Tab) return false;
		if (Key == EKeys::PageUp || Key == EKeys::PageDown) return false;
		static const FKey FKeys[] = { EKeys::F1, EKeys::F2, EKeys::F3, EKeys::F4, EKeys::F5, EKeys::F6, EKeys::F7, EKeys::F8, EKeys::F9, EKeys::F10, EKeys::F11, EKeys::F12 };
		for (const FKey& F : FKeys)
		{
			if (Key == F) return false;
		}
		return true;
	}
}

FDragonNavConfig::FDragonNavConfig()
{
	// Tab is the Chart key (and closes it): tab-order navigation would fight it.
	bTabNavigation = false;
	bKeyNavigation = true;
	bAnalogNavigation = true;
	bIgnoreModifiersForNavigationActions = true;
	AnalogNavigationHorizontalThreshold = 0.5f;
	AnalogNavigationVerticalThreshold = 0.5f;
	AnalogHorizontalKey = EKeys::Gamepad_LeftX;
	AnalogVerticalKey = EKeys::Gamepad_LeftY;

	RebuildFromBindings();
	BindingsHandle = FDragonActions::Get().OnBindingsChanged.AddRaw(this, &FDragonNavConfig::RebuildFromBindings);
	// The Circle-confirm setting swaps the pad's Accept and Back.
	SettingsHandle = FDragonUISettings::OnChanged().AddLambda([this](EDragonSettingsGroup Groups)
	{
		if (EnumHasAnyFlags(Groups, EDragonSettingsGroup::Controls)) RebuildFromBindings();
	});
}

FDragonNavConfig::~FDragonNavConfig()
{
	FDragonActions::Get().OnBindingsChanged.Remove(BindingsHandle);
	FDragonUISettings::OnChanged().Remove(SettingsHandle);
}

void FDragonNavConfig::RebuildFromBindings()
{
	KeyEventRules.Reset();
	KeyActionRules.Reset();
	LetterKeys.Reset();
	const FDragonActions& Actions = FDragonActions::Get();

	const auto AddDirection = [&](EDragonAction Action, EUINavigation Direction)
	{
		const FDragonBinding& B = Actions.Binding(Action);
		for (const FKey& K : B.Kbm)
		{
			KeyEventRules.Add(K, Direction);
			if (IsTextKey(K)) LetterKeys.Add(K);
		}
		for (const FKey& K : B.Pad) KeyEventRules.Add(K, Direction);
	};
	AddDirection(EDragonAction::MenuUp, EUINavigation::Up);
	AddDirection(EDragonAction::MenuDown, EUINavigation::Down);
	AddDirection(EDragonAction::MenuLeft, EUINavigation::Left);
	AddDirection(EDragonAction::MenuRight, EUINavigation::Right);

	const FDragonBinding& Accept = Actions.Binding(EDragonAction::MenuAccept);
	const FDragonBinding& Back = Actions.Binding(EDragonAction::MenuBack);
	const auto AddAction = [&](const FKey& K, EUINavigationAction What)
	{
		KeyActionRules.Add(K, What);
		if (IsTextKey(K)) LetterKeys.Add(K);
	};
	for (const FKey& K : Accept.Kbm) AddAction(K, EUINavigationAction::Accept);
	for (const FKey& K : Back.Kbm) AddAction(K, EUINavigationAction::Back);
	// Explicit pad buttons instead of the engine's Virtual_Gamepad_Accept/Back, so the swap is ours
	// (and the Controls page and glyphs agree with what a press does).
	const bool bCircle = FDragonUISettings::Get().bConfirmCircle;
	for (const FKey& K : (bCircle ? Back : Accept).Pad) AddAction(K, EUINavigationAction::Accept);
	for (const FKey& K : (bCircle ? Accept : Back).Pad) AddAction(K, EUINavigationAction::Back);
	RepeatKey = FKey();
}

bool FDragonNavConfig::IsTextFieldFocused()
{
	if (!FSlateApplication::IsInitialized()) return false;
	const TSharedPtr<SWidget> Focused = FSlateApplication::Get().GetKeyboardFocusedWidget();
	if (!Focused.IsValid()) return false;
	static const FName TextTypes[] = { FName(TEXT("SEditableText")), FName(TEXT("SMultiLineEditableText")),
		FName(TEXT("SEditableTextBox")), FName(TEXT("SMultiLineEditableTextBox")), FName(TEXT("SDragonTextField")) };
	const FName Type = Focused->GetType();
	for (const FName& T : TextTypes)
	{
		if (Type == T) return true;
	}
	return false;
}

bool FDragonNavConfig::PassRepeat(const FKeyEvent& InKeyEvent) const
{
	// Several widgets may ask about the same event; the first answer stands for the frame.
	const FKey Key = InKeyEvent.GetKey();
	if (Key == RepeatKey && RepeatFrame == GFrameCounter) return bRepeatPassed;
	RepeatFrame = GFrameCounter;

	const double Now = FPlatformTime::Seconds();
	if (!InKeyEvent.IsRepeat() || Key != RepeatKey)
	{
		RepeatKey = Key;
		RepeatLastAt = Now;
		RepeatCount = 0;
		bRepeatPassed = true;
		return true;
	}
	// The OS repeats at the player's keyboard rate (often 30 a second); menus move at ours.
	bRepeatPassed = Now - RepeatLastAt >= GetRepeatRateForPressure(1.f, RepeatCount);
	if (bRepeatPassed)
	{
		RepeatLastAt = Now;
		++RepeatCount;
	}
	return bRepeatPassed;
}

EUINavigation FDragonNavConfig::GetNavigationDirectionFromKey(const FKeyEvent& InKeyEvent) const
{
	const FKey Key = InKeyEvent.GetKey();
	const EUINavigation* Rule = KeyEventRules.Find(Key);
	if (!Rule || !bKeyNavigation) return EUINavigation::Invalid;
	if (LetterKeys.Contains(Key) && IsTextFieldFocused()) return EUINavigation::Invalid;
	// Cmd+W, Ctrl+S and friends are shortcuts, not steps through a menu.
	if (InKeyEvent.IsControlDown() || InKeyEvent.IsCommandDown() || InKeyEvent.IsAltDown()) return EUINavigation::Invalid;
	return PassRepeat(InKeyEvent) ? *Rule : EUINavigation::Invalid;
}

EUINavigationAction FDragonNavConfig::GetNavigationActionFromKey(const FKeyEvent& InKeyEvent) const
{
	const FKey Key = InKeyEvent.GetKey();
	const EUINavigationAction* Action = KeyActionRules.Find(Key);
	if (!Action) return EUINavigationAction::Invalid;
	// Space and Backspace are Accept and Back in menus but characters in a text field.
	if (LetterKeys.Contains(Key) && IsTextFieldFocused()) return EUINavigationAction::Invalid;
	const bool bModifier = InKeyEvent.IsControlDown() || InKeyEvent.IsAltDown() || InKeyEvent.IsCommandDown() || InKeyEvent.IsShiftDown();
	if (bModifier && !bIgnoreModifiersForNavigationActions) return EUINavigationAction::Invalid;
	return *Action;
}

PRAGMA_DISABLE_DEPRECATION_WARNINGS
EUINavigationAction FDragonNavConfig::GetNavigationActionForKey(const FKey& InKey) const
{
	const EUINavigationAction* Action = KeyActionRules.Find(InKey);
	return Action ? *Action : EUINavigationAction::Invalid;
}
PRAGMA_ENABLE_DEPRECATION_WARNINGS

float FDragonNavConfig::GetRepeatRateForPressure(float InPressure, int32 InRepeats) const
{
	// One rate whatever the stick's pressure: the D-pad, the keys and the stick feel the same.
	return InRepeats == 0 ? RepeatDelayS : RepeatEveryS;
}
