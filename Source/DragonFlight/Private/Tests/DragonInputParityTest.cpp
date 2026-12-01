#include "UI/DragonInput.h"
#include "DragonFlight.h"
#include "Framework/Application/SlateApplication.h"
#include "GenericPlatform/ICursor.h"
#include "Misc/AutomationTest.h"

// DragonFlight.UI.InputParity (IMPL_M1C §9.5). Run on the mini: Tools/mini.sh test DragonFlight.UI.InputParity input.
//
// The flight keys must be exactly the old DragonPawn.cpp GatherInput lists, as engine FKeys, through
// the same device filters the pawn now uses (IMPL_M1C §10 edit E2): if this passes, -Bench and
// AutoShot 40-44 read the same keys as before. Tests/Core/test_bindings.cpp checks the same table
// on the file; this checks what FDragonActions actually built from it. The table is reset to the
// defaults for the checks and re-loaded at the end, so the player's own bindings come back.

#if WITH_DEV_AUTOMATION_TESTS

// If UE 5.8 ever rejects this OR of enum-class flags, the fallback is
//   EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter
#define DRAGON_INPUT_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace DragonInputTest
{
	using EA = EDragonAction;
	using ED = EDragonDevices;

	/** One read the pawn or controller made before M1C: AnyDown/AnyPressed over a literal list. */
	struct FParityRow
	{
		const TCHAR* Where;
		EDragonAction Action;
		EDragonDevices Devices;
		TArray<FKey> Keys;
	};

	TArray<FParityRow> ParityTable()
	{
		return {
			{ TEXT("W"), EA::Faster, ED::All, { EKeys::W } },
			{ TEXT("S"), EA::Slower, ED::All, { EKeys::S } },
			{ TEXT("A"), EA::TurnLeft, ED::All, { EKeys::A } },
			{ TEXT("D"), EA::TurnRight, ED::All, { EKeys::D } },
			{ TEXT("Vertical up / bUpPressed"), EA::Climb, ED::All, { EKeys::SpaceBar } },
			{ TEXT("Vertical down"), EA::Sink, ED::All, { EKeys::LeftControl, EKeys::C, EKeys::K } },
			{ TEXT("bSprint"), EA::Sprint, ED::All, { EKeys::LeftShift, EKeys::RightShift } },
			{ TEXT("bBurst"), EA::Burst, ED::All, { EKeys::F, EKeys::J, EKeys::B, EKeys::Gamepad_FaceButton_Bottom } },
			{ TEXT("Strafe right"), EA::StrafeRight, ED::All, { EKeys::X, EKeys::P, EKeys::Gamepad_FaceButton_Right } },
			{ TEXT("Strafe left"), EA::StrafeLeft, ED::All, { EKeys::Z, EKeys::O, EKeys::Gamepad_FaceButton_Left } },
			{ TEXT("KL"), EA::KnifeLeft, ED::All, { EKeys::Q, EKeys::L, EKeys::Gamepad_LeftShoulder } },
			{ TEXT("KR"), EA::KnifeRight, ED::All, { EKeys::E, EKeys::Semicolon, EKeys::Gamepad_RightShoulder } },
			{ TEXT("bLand"), EA::Land, ED::All, { EKeys::I, EKeys::R } },
			{ TEXT("bFire"), EA::Fire, ED::All, { EKeys::One, EKeys::U, EKeys::LeftMouseButton, EKeys::Gamepad_RightTrigger } },
			{ TEXT("bFirePressed"), EA::Fire, ED::KeyboardMouse, { EKeys::One, EKeys::U, EKeys::LeftMouseButton } },
			{ TEXT("bFire with climb on R2"), EA::Fire, ED::KeyboardMouse, { EKeys::One, EKeys::U, EKeys::LeftMouseButton } },
			{ TEXT("bAim"), EA::Aim, ED::All, { EKeys::RightMouseButton, EKeys::Two } },
			// M2 gave the pad's D-pad up/down to Huff and the tail sweep (IMPL_M2 playtest notes: FaceCamera is
			// keyboard-only by default, Recentre keeps RS-click), so those two lost their D-pad keys.
			{ TEXT("bAlignDragon"), EA::FaceCamera, ED::All, { EKeys::G, EKeys::H } },
			{ TEXT("bRecenter"), EA::Recentre, ED::All, { EKeys::V, EKeys::MiddleMouseButton, EKeys::Gamepad_RightThumbstick } },
			{ TEXT("panel open: bFire"), EA::Fire, ED::Keyboard | ED::Pad, { EKeys::One, EKeys::U, EKeys::Gamepad_RightTrigger } },
			{ TEXT("panel open: bFirePressed"), EA::Fire, ED::Keyboard, { EKeys::One, EKeys::U } },
			{ TEXT("panel open: bAim"), EA::Aim, ED::Keyboard, { EKeys::Two } },
			{ TEXT("BoomDelta held +"), EA::BoomOut, ED::Pad, { EKeys::Gamepad_DPad_Right } },
			{ TEXT("BoomDelta held -"), EA::BoomIn, ED::Pad, { EKeys::Gamepad_DPad_Left } },
			{ TEXT("BoomDelta wheel +"), EA::BoomOut, ED::KeyboardMouse, { EKeys::MouseScrollDown } },
			{ TEXT("BoomDelta wheel -"), EA::BoomIn, ED::KeyboardMouse, { EKeys::MouseScrollUp } },
			{ TEXT("cruise reset"), EA::CruiseReset, ED::All, { EKeys::Gamepad_LeftThumbstick } },
			// The controller's PlayerTick keys (DragonGameMode.cpp, edit C6).
			{ TEXT("Esc"), EA::Pause, ED::KeyboardMouse, { EKeys::Escape } },
			{ TEXT("Tab / M"), EA::Chart, ED::KeyboardMouse, { EKeys::Tab, EKeys::M } },
			{ TEXT("T"), EA::SkyTime, ED::KeyboardMouse, { EKeys::T } },
			{ TEXT("Slash / F1"), EA::ControlsRef, ED::KeyboardMouse, { EKeys::F1, EKeys::Slash } },
			{ TEXT("F2"), EA::DevQuality, ED::KeyboardMouse, { EKeys::F2 } },
			{ TEXT("F3"), EA::DevTime, ED::KeyboardMouse, { EKeys::F3 } },
			{ TEXT("F4"), EA::DevWeather, ED::KeyboardMouse, { EKeys::F4 } },
			{ TEXT("F5"), EA::DevRes, ED::KeyboardMouse, { EKeys::F5 } },
			{ TEXT("F6"), EA::HudCycle, ED::KeyboardMouse, { EKeys::F6 } },
			{ TEXT("F8"), EA::Report, ED::KeyboardMouse, { EKeys::F8 } },
		};
	}

	FString Join(TArray<FKey> Keys)
	{
		Keys.Sort([](const FKey& A, const FKey& B) { return A.GetFName().LexicalLess(B.GetFName()); });
		FString Out;
		for (const FKey& K : Keys) Out += (Out.IsEmpty() ? TEXT("") : TEXT(",")) + K.ToString();
		return Out;
	}

	/** The keys the queries look at for Action over Devices: every bound key Matches() accepts. */
	TArray<FKey> KeysRead(const FDragonActions& A, EDragonAction Action, EDragonDevices Devices)
	{
		TArray<FKey> Out;
		const FDragonBinding& B = A.Binding(Action);
		for (const FKey& K : B.Kbm)
		{
			if (A.Matches(K, Action, Devices)) Out.AddUnique(K);
		}
		for (const FKey& K : B.Pad)
		{
			if (A.Matches(K, Action, Devices)) Out.AddUnique(K);
		}
		return Out;
	}

	FKeyEvent KeyDown(const FKey& Key)
	{
		return FKeyEvent(Key, FModifierKeysState(), 0, false, 0, 0);
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonInputParityTest, "DragonFlight.UI.InputParity", DRAGON_INPUT_TEST_FLAGS)

bool FDragonInputParityTest::RunTest(const FString& Parameters)
{
	using namespace DragonInputTest;

	FDragonActions& A = FDragonActions::Get();
	TestTrue(TEXT("bindings load (file or built-in)"), A.Load());
	A.ResetAll();   // in memory only: the defaults, whatever the player changed

	// --- parity --------------------------------------------------------------------------------
	for (const FParityRow& Row : ParityTable())
	{
		const FString Got = Join(KeysRead(A, Row.Action, Row.Devices));
		const FString Want = Join(Row.Keys);
		TestEqual(*FString::Printf(TEXT("parity %s (%s)"), Row.Where, *FDragonActions::EnumToId(Row.Action).ToString()), Got, Want);
		TestEqual(*FString::Printf(TEXT("defaults equal live for %s"), *FDragonActions::EnumToId(Row.Action).ToString()),
			Join(TArray<FKey>(A.DefaultBinding(Row.Action).Kbm)) + TEXT("|") + Join(TArray<FKey>(A.DefaultBinding(Row.Action).Pad)),
			Join(TArray<FKey>(A.Binding(Row.Action).Kbm)) + TEXT("|") + Join(TArray<FKey>(A.Binding(Row.Action).Pad)));
	}
	for (EDragonAction Action : { EA::Faster, EA::Slower, EA::TurnLeft, EA::TurnRight, EA::Climb, EA::Sink, EA::Sprint, EA::Land, EA::Aim })
	{
		TestEqual(*FString::Printf(TEXT("%s has no pad buttons (the pad uses the sticks)"), *FDragonActions::EnumToId(Action).ToString()), A.Binding(Action).Pad.Num(), 0);
	}
	for (int32 i = 0; i < (int32)EDragonAction::Count; ++i)
	{
		EDragonAction Back = EDragonAction::Count;
		TestTrue(TEXT("ids round-trip"), FDragonActions::IdToEnum(FDragonActions::EnumToId((EDragonAction)i), Back) && Back == (EDragonAction)i);
	}
	TestEqual(TEXT("primary keyboard key of Burst"), A.PrimaryKey(EA::Burst, EUiInputDevice::KeyboardMouse).ToString(), EKeys::F.ToString());
	TestEqual(TEXT("primary pad button of Burst"), A.PrimaryKey(EA::Burst, EUiInputDevice::Gamepad).ToString(), EKeys::Gamepad_FaceButton_Bottom.ToString());
	TestFalse(TEXT("the keycap label of Space is short"), FDragonActions::KeyLabel(EKeys::SpaceBar).IsEmpty());

	// --- conflicts and rebinding ---------------------------------------------------------------
	TestEqual(TEXT("Land/Interact share R"), (int32)A.ConflictFor(EA::Interact, EKeys::R), (int32)EA::Count);
	TestEqual(TEXT("Sink (air) and Crouch (ground) share C"), (int32)A.ConflictFor(EA::Crouch, EKeys::C), (int32)EA::Count);
	TestEqual(TEXT("W on a knife edge meets Faster"), (int32)A.ConflictFor(EA::KnifeLeft, EKeys::W), (int32)EA::Faster);
	TestEqual(TEXT("F1 on Pause meets Controls"), (int32)A.ConflictFor(EA::Pause, EKeys::F1), (int32)EA::ControlsRef);
	TestEqual(TEXT("W for a menu action meets Move up (menu against menu)"), (int32)A.ConflictFor(EA::MenuSecondary, EKeys::W), (int32)EA::MenuUp);
	TestEqual(TEXT("menu keys never meet flight keys"), (int32)A.ConflictFor(EA::MenuSecondary, EKeys::G), (int32)EA::Count);

	TestTrue(TEXT("swap W onto knife edge left"), A.SwapWithConflict(EA::KnifeLeft, EDragonBindSlot::Kbm0, EKeys::W));
	TestEqual(TEXT("knife edge left now W"), A.KeyInSlot(EA::KnifeLeft, EDragonBindSlot::Kbm0).ToString(), EKeys::W.ToString());
	TestEqual(TEXT("Faster took Q"), A.KeyInSlot(EA::Faster, EDragonBindSlot::Kbm0).ToString(), EKeys::Q.ToString());
	TestTrue(TEXT("both changed"), A.IsChanged(EA::KnifeLeft) && A.IsChanged(EA::Faster));
	TestFalse(TEXT("Pause keeps its last key"), A.Clear(EA::Pause, EDragonBindSlot::Kbm0));
	TestFalse(TEXT("dev keys are not rebindable"), A.Bind(EA::DevTime, EDragonBindSlot::Kbm0, EKeys::G));
	TestFalse(TEXT("a keyboard key does not go in a pad slot"), A.Bind(EA::Burst, EDragonBindSlot::Pad0, EKeys::G));
	TestTrue(TEXT("a third keyboard key"), A.Bind(EA::Climb, EDragonBindSlot::Kbm1, EKeys::Nine));
	TestEqual(TEXT("Climb's second key"), A.KeyInSlot(EA::Climb, EDragonBindSlot::Kbm1).ToString(), EKeys::Nine.ToString());
	A.ResetAll();
	TestFalse(TEXT("reset clears changes"), A.IsChanged(EA::KnifeLeft) || A.IsChanged(EA::Faster) || A.IsChanged(EA::Climb));

	// --- capture (a private preprocessor: the registered one is the subsystem's) --------------
	if (FSlateApplication::IsInitialized())
	{
		FSlateApplication& App = FSlateApplication::Get();
		const TSharedRef<FDragonInputPreprocessor> P = MakeShared<FDragonInputPreprocessor>();
		EDragonCaptureResult Result = EDragonCaptureResult::TimedOut;
		FKey Got;
		int32 Calls = 0;
		const auto Done = [&Result, &Got, &Calls](EDragonCaptureResult R, FKey K) { Result = R; Got = K; ++Calls; };

		A.BeginCapture(ED::KeyboardMouse, Done);
		TestTrue(TEXT("capturing"), A.IsCapturing());
		TestTrue(TEXT("the captured key is consumed"), P->HandleKeyDownEvent(App, KeyDown(EKeys::G)));
		TestTrue(TEXT("captured G"), Calls == 1 && Result == EDragonCaptureResult::Captured && Got == EKeys::G && !A.IsCapturing());
		TestFalse(TEXT("keys pass again after the capture"), P->HandleKeyDownEvent(App, KeyDown(EKeys::G)));

		A.BeginCapture(ED::KeyboardMouse, Done);
		P->HandleKeyDownEvent(App, KeyDown(EKeys::Escape));
		TestTrue(TEXT("Esc cancels"), Calls == 2 && Result == EDragonCaptureResult::Cancelled);

		A.BeginCapture(ED::KeyboardMouse, Done);
		P->HandleKeyDownEvent(App, KeyDown(EKeys::BackSpace));
		TestTrue(TEXT("Backspace clears"), Calls == 3 && Result == EDragonCaptureResult::Cleared);

		A.BeginCapture(ED::Pad, Done);
		TestTrue(TEXT("a key on a pad cell is swallowed"), P->HandleKeyDownEvent(App, KeyDown(EKeys::G)));
		TestTrue(TEXT("...and ignored"), Calls == 3 && A.IsCapturing());
		P->HandleKeyDownEvent(App, KeyDown(EKeys::Gamepad_FaceButton_Top));
		TestTrue(TEXT("pad button captured"), Calls == 4 && Result == EDragonCaptureResult::Captured && Got == EKeys::Gamepad_FaceButton_Top);

		A.BeginCapture(ED::KeyboardMouse, Done);
		A.BeginCapture(ED::KeyboardMouse, Done);
		TestTrue(TEXT("a second capture cancels the first"), Calls == 5 && Result == EDragonCaptureResult::Cancelled && A.IsCapturing());
		A.CancelCapture();
		TestTrue(TEXT("CancelCapture reports Cancelled"), Calls == 6 && !A.IsCapturing());

		if (const TSharedPtr<ICursor> Cursor = App.GetPlatformCursor())
		{
			A.BeginCapture(ED::KeyboardMouse, Done, 0.f);
			P->Tick(0.f, App, Cursor.ToSharedRef());
			TestTrue(TEXT("times out on the tick"), Calls == 7 && Result == EDragonCaptureResult::TimedOut && !A.IsCapturing());
		}

		// --- navigation from the menu bindings ---------------------------------------------------
		const TSharedRef<FDragonNavConfig> Nav = MakeShared<FDragonNavConfig>();
		TestEqual(TEXT("W moves up"), (int32)Nav->GetNavigationDirectionFromKey(KeyDown(EKeys::W)), (int32)EUINavigation::Up);
		TestEqual(TEXT("Right moves right"), (int32)Nav->GetNavigationDirectionFromKey(KeyDown(EKeys::Right)), (int32)EUINavigation::Right);
		TestEqual(TEXT("D-pad down moves down"), (int32)Nav->GetNavigationDirectionFromKey(KeyDown(EKeys::Gamepad_DPad_Down)), (int32)EUINavigation::Down);
		TestEqual(TEXT("Tab does not navigate (it is the Chart key)"), (int32)Nav->GetNavigationDirectionFromKey(KeyDown(EKeys::Tab)), (int32)EUINavigation::Invalid);
		TestEqual(TEXT("Enter accepts"), (int32)Nav->GetNavigationActionFromKey(KeyDown(EKeys::Enter)), (int32)EUINavigationAction::Accept);
		TestEqual(TEXT("Escape goes back"), (int32)Nav->GetNavigationActionFromKey(KeyDown(EKeys::Escape)), (int32)EUINavigationAction::Back);
	}
	else
	{
		AddInfo(TEXT("no Slate application: capture and navigation checks skipped"));
	}

	// The player's own bindings back.
	A.Load();
	return true;
}

#endif
