#include "UI/DragonUISubsystem.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"
#include "UI/Screens/SDragonScreen.h"
#include "UI/Screens/SDragonHub.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "HAL/FileManager.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/AutomationTest.h"
#include "Misc/FileHelper.h"
#include "Misc/Paths.h"

// DragonFlight.UI.Core (IMPL_M1C §9.5): style tokens are sRGB (decoded), Tune.json reloads, settings clamp,
// and on a running game the stack, modal, pause rule and the legacy int-Screen shim behave as the
// contract says. Run on the mini: Tools/mini.sh test DragonFlight.UI ui.
// Without a game world (a bare editor) the stack part is skipped with a note, not failed.

#if WITH_DEV_AUTOMATION_TESTS

#define DRAGON_UI_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace DragonUICoreTest
{
	/** The running game's world (Game or PIE), nullptr in a bare editor. */
	UWorld* FindGameWorld()
	{
		if (!GEngine) return nullptr;
		for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
		{
			if ((Ctx.WorldType == EWorldType::Game || Ctx.WorldType == EWorldType::PIE) && Ctx.World()) return Ctx.World();
		}
		return nullptr;
	}

	bool WriteUtf8(const FString& Path, const FString& Text)
	{
		return FFileHelper::SaveStringToFile(Text, *Path, FFileHelper::EEncodingOptions::ForceUTF8WithoutBOM);
	}

	EDragonHubTab HubTab(UDragonUISubsystem& UI)
	{
		const TSharedPtr<SDragonScreen> Top = UI.GetTopWidget();
		return (Top.IsValid() && Top->GetScreenId() == EDragonScreen::Hub) ? StaticCastSharedPtr<SDragonHub>(Top)->GetActiveTab() : EDragonHubTab::Count;
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonUICoreTest, "DragonFlight.UI.Core", DRAGON_UI_TEST_FLAGS)

bool FDragonUICoreTest::RunTest(const FString& Parameters)
{
	using namespace DragonUICoreTest;

	// --- tokens are sRGB (DragonUIStyle.h): decoded through FColor, so Slate shows the spec's hex ---
	{
		const FLinearColor Bronze = FDragonUIStyle::Token(TEXT("CCA36B"), 0.95f);
		const FLinearColor Decoded = FLinearColor::FromSRGBColor(FColor(0xCC, 0xA3, 0x6B));
		TestTrue(TEXT("Token CCA36B @ 0.95 is the sRGB decode"), Bronze.Equals(FLinearColor(Decoded.R, Decoded.G, Decoded.B, 0.95f), 0.002f));
		TestTrue(TEXT("Token CCA36B round-trips to #CCA36B"), Bronze.ToFColor(true) == FColor(0xCC, 0xA3, 0x6B, Bronze.ToFColor(true).A));
		TestFalse(TEXT("Token is not the raw digits read as linear"), Bronze.Equals(FLinearColor(0.80f, 0.64f, 0.42f, 0.95f), 0.05f));
		TestTrue(TEXT("8-digit hex carries alpha"), FDragonUIStyle::Token(TEXT("#FF000080")).Equals(FLinearColor(1.f, 0.f, 0.f, 128.f / 255.f), 0.002f));
		TestTrue(TEXT("Night 05080C stays near black (not slate)"), FDragonUIStyle::Token(TEXT("05080C")).GetLuminance() < 0.005f);
		if (!FDragonUITune::Has(FName(TEXT("Color.Bronze"))))
		{
			TestTrue(TEXT("Color(Bronze) == Token(CCA36B, 0.95)"), FDragonUIStyle::Color(EDragonColor::Bronze).Equals(Bronze, 0.002f));
		}
		TestTrue(TEXT("AlphaMul multiplies the token's alpha"), FMath::IsNearlyEqual(FDragonUIStyle::Color(EDragonColor::Hairline, 0.5f).A, 0.05f, 0.002f));
		TestTrue(TEXT("Speaker colour 2 shows as #E3B7A0"), FDragonUIStyle::SpeakerColor(2).ToFColor(true).R == 0xE3 && FDragonUIStyle::SpeakerColor(2).ToFColor(true).G == 0xB7);
		// Round 2: no speaker wears a semantic colour (Plasma 8FB3FF, Moss 9CC48A).
		for (int32 i = 0; i < 6; ++i)
		{
			const FColor Sp = FDragonUIStyle::SpeakerColor(i).ToFColor(true);
			TestFalse(TEXT("a speaker colour is not the spark colour"), Sp.R == 0x8F && Sp.G == 0xB3 && Sp.B == 0xFF);
			TestFalse(TEXT("a speaker colour is not near Moss"), FMath::Abs(Sp.R - 0x9C) < 12 && FMath::Abs(Sp.G - 0xC4) < 12 && FMath::Abs(Sp.B - 0x8A) < 12);
		}
		TestTrue(TEXT("a bad hex is loud magenta, not black"), FDragonUIStyle::Token(TEXT("XYZ123")).Equals(FLinearColor(1.f, 0.f, 1.f, 1.f)));
	}

	// --- type specs, case rules, motion ---------------------------------------------------------
	{
		TestEqual(TEXT("H1 is 40 px"), FDragonUIStyle::TypeSpec(EDragonType::H1).Px, 40.f);
		TestEqual(TEXT("Eyebrow tracking 240"), FDragonUIStyle::TypeSpec(EDragonType::Eyebrow).Tracking, 240);
		TestTrue(TEXT("Micro is upper case"), FDragonUIStyle::TypeSpec(EDragonType::Micro).bUpper);
		TestEqual(TEXT("Cased(Eyebrow)"), FDragonUIStyle::Cased(EDragonType::Eyebrow, FString(TEXT("Chapter iii"))), FString(TEXT("CHAPTER III")));
		TestEqual(TEXT("Cased(Body) leaves the text"), FDragonUIStyle::Cased(EDragonType::Body, FString(TEXT("Varðey"))), FString(TEXT("Varðey")));
		const FSlateFontInfo Body = FDragonUIStyle::Font(EDragonType::Body, 0.f, true);
		TestTrue(TEXT("Body unscaled is 18 px = 13.5 pt"), FMath::IsNearlyEqual(Body.Size, 13.5f, 0.01f));
		TestEqual(TEXT("Eyebrow letter spacing"), FDragonUIStyle::Font(EDragonType::Eyebrow).LetterSpacing, 240);
		TestTrue(TEXT("Numeral at 30 px ignores text scale"), FMath::IsNearlyEqual(FDragonUIStyle::Font(EDragonType::Numeral, 30.f, true).Size, 22.5f, 0.01f));
		const FSlateFontInfo Outlined = FDragonUIStyle::WithOutline(Body);
		TestTrue(TEXT("WithOutline adds an outline"), Outlined.OutlineSettings.OutlineSize >= 1);
		if (!FDragonUIStyle::IsReducedMotion() && !FDragonUITune::Has(FName(TEXT("Motion.Screen"))))
		{
			TestTrue(TEXT("Screen motion 420 ms"), FMath::IsNearlyEqual(FDragonUIStyle::Motion(EDragonMotion::Screen), 0.42f, 0.001f));
		}
		const uint32 Serial = FDragonUIStyle::GetSerial();
		FDragonUIStyle::Invalidate();
		TestNotEqual(TEXT("Invalidate moves the serial"), FDragonUIStyle::GetSerial(), Serial);
		TestEqual(TEXT("Roman 4"), FDragonUIFormat::Roman(4).ToString(), FString(TEXT("IV")));
		TestEqual(TEXT("Roman 11"), FDragonUIFormat::Roman(11).ToString(), FString(TEXT("XI")));
		TestEqual(TEXT("Roman 1999"), FDragonUIFormat::Roman(1999).ToString(), FString(TEXT("MCMXCIX")));
		if (FDragonStrings::Find(FName(TEXT("ui.fmt.playtime_hm"))))
		{
			TestEqual(TEXT("Playtime 7 h 12 m"), FDragonUIFormat::Playtime(7.f * 3600.f + 12.f * 60.f + 30.f).ToString(), FString(TEXT("7 h 12 m")));
			if (FDragonUISettings::Get().Units != EDragonUnits::Imperial)
			{
				TestEqual(TEXT("Distance 2.4 km"), FDragonUIFormat::Distance(2412.f).ToString(), FString(TEXT("2.4 km")));
				TestEqual(TEXT("Distance 820 m"), FDragonUIFormat::Distance(818.f).ToString(), FString(TEXT("820 m")));
			}
			if (FDragonUISettings::Get().bClock24) TestEqual(TEXT("Clock 06:40"), FDragonUIFormat::Clock(6.f + 40.f / 60.f + 0.001f).ToString(), FString(TEXT("06:40")));
		}
		else AddInfo(TEXT("core.csv strings not loaded (integrator edit H): format text checks skipped"));
		if (FDragonUISettings::Get().Units != EDragonUnits::Metric)
		{
			TestEqual(TEXT("44.704 m/s is 100 MPH (the canvas HUD's conversion)"), FDragonUIFormat::SpeedValue(44.704f), 100);
		}
	}

	// --- settings clamp and the hunt presets (a local struct: the player's settings are untouched)
	{
		FDragonUISettings S;
		S.TextScale = 9.f;
		S.SafeArea = 0.2f;
		S.SnareSlowTime = 0.3f;
		S.HudMode = (EDragonHudMode)17;
		S.StickInner = 0.35f;
		S.StickOuter = 0.2f;
		S.Sanitize();
		TestEqual(TEXT("TextScale clamps to 1.5"), S.TextScale, 1.5f);
		TestEqual(TEXT("SafeArea clamps to 0.85"), S.SafeArea, 0.85f);
		TestEqual(TEXT("SnareSlowTime snaps to 50 %"), S.SnareSlowTime, 0.5f);
		TestTrue(TEXT("an out-of-range enum clamps"), S.HudMode == EDragonHudMode::Off);
		TestTrue(TEXT("outer dead zone stays above inner"), S.StickOuter >= S.StickInner + 0.1f - KINDA_SMALL_NUMBER);
		S.Difficulty = EDragonDifficulty::Gentle;
		TestEqual(TEXT("Gentle sight 0.7"), S.HuntMultiplier(0), 0.7f);
		TestEqual(TEXT("Gentle grip 0.6"), S.HuntMultiplier(2), 0.6f);
		S.Difficulty = EDragonDifficulty::Relentless;
		TestEqual(TEXT("Relentless aim 1.2"), S.HuntMultiplier(1), 1.2f);
		S.Difficulty = EDragonDifficulty::Watchful;
		TestEqual(TEXT("Watchful 1"), S.HuntMultiplier(3), 1.f);
		S.Difficulty = EDragonDifficulty::Custom;
		S.HuntAim = 1.4f;
		TestEqual(TEXT("Custom uses the sliders"), S.HuntMultiplier(1), 1.4f);
		TestTrue(TEXT("Defaults: metric, Contextual"), FDragonUISettings::Defaults().Units == EDragonUnits::Metric && FDragonUISettings::Defaults().HudMode == EDragonHudMode::Contextual);
	}

	// --- Tune.json reload from a temporary file ------------------------------------------------
	{
		const FString Path = FPaths::ConvertRelativePathToFull(FPaths::ProjectSavedDir() / TEXT("Automation/UiTuneTest.json"));
		const uint32 Before = FDragonUITune::GetSerial();
		TestTrue(TEXT("write the temp tune file"), WriteUtf8(Path, TEXT("{ \"_note\": \"test\", \"Test.Number\": 42.5, \"Color.TestTone\": \"FF000080\" }")));
		FDragonUITune::SetPathOverride(Path);
		TestTrue(TEXT("Reload reads the temp file"), FDragonUITune::Reload());
		TestNotEqual(TEXT("Reload moves the serial"), FDragonUITune::GetSerial(), Before);
		TestEqual(TEXT("F reads a number"), FDragonUITune::F(FName(TEXT("Test.Number")), 0.f), 42.5f);
		TestEqual(TEXT("F falls back to the default"), FDragonUITune::F(FName(TEXT("Test.Missing")), 3.f), 3.f);
		TestTrue(TEXT("Color reads hex (sRGB-decoded, as Token)"), FDragonUITune::Color(FName(TEXT("Color.TestTone")), FLinearColor::Black).Equals(FLinearColor(1.f, 0.f, 0.f, 128.f / 255.f), 0.002f));
		const FDragonTuned Cached(TEXT("Test.Number"), 1.f);
		TestEqual(TEXT("FDragonTuned reads the file"), Cached.Get(), 42.5f);

		// A half-typed save during hot reload must keep the old values.
		WriteUtf8(Path, TEXT("{ \"Test.Number\": 7, "));
		AddExpectedMessagePlain(TEXT("kept the previous values"), ELogVerbosity::Warning, EAutomationExpectedMessageFlags::Contains, 1);
		TestFalse(TEXT("Reload refuses broken JSON"), FDragonUITune::Reload());
		TestEqual(TEXT("broken JSON keeps the old value"), FDragonUITune::F(FName(TEXT("Test.Number")), 0.f), 42.5f);

		WriteUtf8(Path, TEXT("{ \"Test.Number\": 7 }"));
		TestTrue(TEXT("Reload after the fix"), FDragonUITune::Reload());
		TestEqual(TEXT("FDragonTuned follows the serial"), Cached.Get(), 7.f);
		TestFalse(TEXT("a key gone from the file is gone"), FDragonUITune::Has(FName(TEXT("Color.TestTone"))));

		FDragonUITune::SetPathOverride(FString());
		FDragonUITune::Reload();
		IFileManager::Get().Delete(*Path, false, true, true);
	}

	// --- stack, modal, pause rule and the legacy shim on the running game ------------------------
	UWorld* World = FindGameWorld();
	UDragonUISubsystem* UI = World ? UDragonUISubsystem::Get(World) : nullptr;
	if (!UI || !UI->GetRoot().IsValid())
	{
		AddInfo(TEXT("no running game with the Slate interface (and its viewport): stack checks skipped"));
		return true;
	}
	const bool bWasShot = UI->IsShotMode();
	UI->SetShotMode(false);
	UI->ResetTo(EDragonScreen::None);
	// Someone else's pause (a scene, the photo director) would make the pause asserts meaningless.
	const bool bCheckPause = !UGameplayStatics::IsGamePaused(World);
	auto Paused = [World]() { return UGameplayStatics::IsGamePaused(World); };

	TestTrue(TEXT("ResetTo(None) = flying"), UI->IsFlying());
	TestEqual(TEXT("flying: legacy Screen 0"), UI->GetLegacyScreen(), 0);
	TestFalse(TEXT("flying: no focus target"), UI->GetFocusTarget().IsValid());

	UI->Push(EDragonScreen::Hub);
	TestTrue(TEXT("Push(Hub) -> top Hub"), UI->GetTop() == EDragonScreen::Hub);
	TestEqual(TEXT("hub: legacy Screen 1"), UI->GetLegacyScreen(), 1);
	TestTrue(TEXT("hub: a focus target"), UI->GetFocusTarget().IsValid());
	if (bCheckPause) TestTrue(TEXT("the hub pauses"), Paused());

	UI->Push(EDragonScreen::Settings);
	TestTrue(TEXT("Push(Settings) -> top Settings"), UI->GetTop() == EDragonScreen::Settings);
	TestEqual(TEXT("two screens"), UI->GetStack().Num(), 2);
	if (bCheckPause) TestTrue(TEXT("Settings inherits the hub's pause"), Paused());
	UI->Pop();
	TestTrue(TEXT("Pop -> back to the hub"), UI->GetTop() == EDragonScreen::Hub);

	UI->OpenHub(EDragonHubTab::Chart);
	TestEqual(TEXT("OpenHub on an open hub switches tab (no second hub)"), UI->GetStack().Num(), 1);
	TestTrue(TEXT("hub on Chart"), HubTab(*UI) == EDragonHubTab::Chart);
	TestEqual(TEXT("hub on Chart: legacy Screen 2"), UI->GetLegacyScreen(), 2);

	UI->Replace(EDragonScreen::Credits);
	TestTrue(TEXT("Replace -> top Credits"), UI->GetTop() == EDragonScreen::Credits);
	TestEqual(TEXT("Replace keeps the depth"), UI->GetStack().Num(), 1);
	if (bCheckPause) TestFalse(TEXT("front-end screens do not pause"), Paused());
	UI->Push(EDragonScreen::Credits);
	TestEqual(TEXT("pushing the top screen again only updates it"), UI->GetStack().Num(), 1);
	UI->Push(EDragonScreen::Settings);
	if (bCheckPause) TestFalse(TEXT("Settings over Credits inherits no-pause"), Paused());
	UI->PopTo(EDragonScreen::Credits);
	TestTrue(TEXT("PopTo(Credits)"), UI->GetTop() == EDragonScreen::Credits && UI->GetStack().Num() == 1);

	// modal: on its own layer, never on the stack; a second waits for the first
	{
		int32 GotA = -9, GotB = -9;
		FDragonModalSpec A;
		A.Id = FName(TEXT("test_a"));
		A.Title = FText::FromString(TEXT("A"));
		A.Options.AddDefaulted(2);
		A.OnChoice = [&GotA](int32 Choice, bool) { GotA = Choice; };
		FDragonModalSpec B = A;
		B.Id = FName(TEXT("test_b"));
		B.OnChoice = [&GotB](int32 Choice, bool) { GotB = Choice; };
		UI->ShowModal(A);
		TestTrue(TEXT("modal open"), UI->IsModalOpen());
		TestEqual(TEXT("the modal is not a stack entry"), UI->GetStack().Num(), 1);
		TestFalse(TEXT("a modal is not flying"), UI->IsFlying());
		UI->ShowModal(B);
		UI->CloseModal(1);
		TestEqual(TEXT("first modal's choice"), GotA, 1);
		TestTrue(TEXT("the queued modal opens after the first"), UI->IsModalOpen());
		UI->CloseModal(-1);
		TestEqual(TEXT("second modal cancelled"), GotB, -1);
		TestFalse(TEXT("no modal left"), UI->IsModalOpen());
	}

	UI->ResetTo(EDragonScreen::None);
	TestEqual(TEXT("ResetTo(None) empties the stack"), UI->GetStack().Num(), 0);
	if (bCheckPause) TestFalse(TEXT("nothing paused after the reset"), Paused());

	// the legacy int Screen (ADragonPlayerController::SetScreen forwards here)
	UI->SetLegacyScreen(2, 0, true);
	TestTrue(TEXT("legacy 2 -> Hub Chart"), UI->GetTop() == EDragonScreen::Hub && HubTab(*UI) == EDragonHubTab::Chart);
	TestEqual(TEXT("legacy 2 mirrors 2"), UI->GetLegacyScreen(), 2);
	if (bCheckPause) TestTrue(TEXT("legacy with bPause pauses"), Paused());
	UI->SetLegacyScreen(1, 1, true);
	TestTrue(TEXT("legacy 1/1 -> Hub Journey (Sky & Time)"), UI->GetTop() == EDragonScreen::Hub && HubTab(*UI) == EDragonHubTab::Journey);
	TestEqual(TEXT("legacy 1 mirrors 1"), UI->GetLegacyScreen(), 1);
	UI->SetLegacyScreen(1, 2, true);
	TestTrue(TEXT("legacy 1/2 -> Hub Settings (Controls)"), HubTab(*UI) == EDragonHubTab::Settings);
	UI->SetLegacyScreen(0, 0, true);
	TestTrue(TEXT("legacy 0 -> flying"), UI->IsFlying());
	UI->SetLegacyScreen(1, 0, false);
	TestTrue(TEXT("legacy 1/0 -> Hub Settings"), HubTab(*UI) == EDragonHubTab::Settings);
	if (bCheckPause) TestFalse(TEXT("legacy without bPause (the photo director's shots) does not pause"), Paused());
	UI->SetLegacyScreen(0, 0, false);
	TestTrue(TEXT("back to flying"), UI->IsFlying());
	if (bCheckPause) TestFalse(TEXT("nothing left paused"), Paused());

	UI->SetShotMode(bWasShot);
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS
