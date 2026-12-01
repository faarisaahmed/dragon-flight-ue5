#include "DragonAtlasSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonMarkers.h"
#include "DragonSaveGame.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonAtlasCore.h"
#include "Core/DragonJson.h"
#include "Core/DragonSaveBlob.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Misc/AutomationTest.h"
#include "UObject/StrongObjectPtr.h"
#include <string>
#include <vector>

// DragonFlight.Atlas.* (IMPL_M3 §7.5). Run on the mini: Tools/mini.sh test DragonFlight.Atlas atlas.
// Both need the running game (-game) for the subsystems; each puts the game's own chart back after.
// The model itself (stamps, codec, veil, blob) is covered on the dev Mac by Tests/Core/test_atlas.cpp.

#if WITH_DEV_AUTOMATION_TESTS

// If UE 5.8 ever rejects this OR of enum-class flags, the fallback is
//   EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter
#define DRAGON_ATLAS_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace DragonAtlasTest
{
	namespace At = DragonCore::Atlas;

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

	/** The fog veil of a whole state, as the subsystem composes it on a rebuild. */
	std::vector<uint8_t> FullVeil(const At::AtlasStateData& S)
	{
		std::vector<uint8_t> Out(static_cast<size_t>(At::ExploredRes) * At::ExploredRes, 0);
		At::Rect All;
		All.X1 = At::ExploredRes;
		All.Y1 = At::ExploredRes;
		At::ComposeVeil(S.Explored, S.Sighted, All, !S.bInked, Out.data(), At::ExploredRes);
		return Out;
	}

	/** A fake flight with something in every member of the blob. */
	At::AtlasStateData MakeFlight(const UDragonWorldStateSubsystem* WS)
	{
		At::AtlasStateData D;
		D.bInked = true;
		D.InkedDay = 2;
		// Out of Varðvík and across the sound, low and then high, stamped as the subsystem does every 0.25 s.
		for (int32 K = 0; K <= 120; ++K)
		{
			const double T = K / 120.0;
			At::StampView(D, -40.0 + 9000.0 * T, -2050.0 + 4000.0 * T * T, K < 60 ? 45.0 : 380.0, K < 90 ? 1.0 : At::VisibilityFactor(0, 1, 0));
		}
		At::RevealViewpoint(D, 3000.0, 1500.0);
		D.Places.Sight("isle_hagey");
		D.Places.Discover("isle_vardey", 1);
		D.Places.Discover("view_test", -1);
		// RestoreData takes in the world state's discoveries; the expected state has them already.
		if (WS)
			for (const std::string& Id : WS->GetData().Discovered) D.Places.Discover(Id, -1);
		for (int32 K = 0; K < 80; ++K) D.Breadcrumbs.Offer(-40.0 + K * 61.3, -2050.0 + K * 17.9, 100.0 + K * 2.0);
		const int32 Nest = D.Pins.Add(1234.5, -987.25, At::PinShape::Eye, At::PinInk::Woad, "nest?");
		const int32 Gone = D.Pins.Add(0.0, 0.0, At::PinShape::Cross, At::PinInk::Madder, "x");
		D.Pins.Add(-5000.0, 4000.0, At::PinShape::Question, At::PinInk::Ochre, "Varðvík ǫ");
		D.Pins.Remove(Gone);
		D.Tracked.Kind = At::TrackKind::Pin;
		D.Tracked.Id = std::to_string(Nest);
		D.Tracked.X = 1234.5;
		D.Tracked.Y = -987.25;
		D.Tracked.SetAtS = 140.0;
		D.Heat.Add(6100.0, -2400.0, 0.6);
		D.Heat.Add(-3000.0, 8000.0, 0.25);
		D.Heat.Decay(3.0);
		D.Heat.Hold("camp_test", 6100.0, -2400.0);
		return D;
	}
}

// --- SaveRoundTrip: the chart through BuildSave's Atlas blob into a fresh state --------------------------------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonAtlasSaveRoundTripTest, "DragonFlight.Atlas.SaveRoundTrip", DRAGON_ATLAS_TEST_FLAGS)

bool FDragonAtlasSaveRoundTripTest::RunTest(const FString& Parameters)
{
	using namespace DragonAtlasTest;
	UWorld* World = FindGameWorld();
	UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	UDragonAtlasSubsystem* Atlas = GI ? GI->GetSubsystem<UDragonAtlasSubsystem>() : nullptr;
	UDragonSaveSubsystem* SS = GI ? GI->GetSubsystem<UDragonSaveSubsystem>() : nullptr;
	UDragonWorldStateSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldStateSubsystem>() : nullptr;
	if (!Atlas || !SS)
	{
		AddError(TEXT("needs the running game (-game): no atlas or save subsystem"));
		return false;
	}

	// The game's own chart, to put back exactly at the end (the blob restores the mode, the copy the bits).
	const At::AtlasStateData Original = Atlas->GetData();
	const DragonCore::Json OriginalBlob = Atlas->CaptureData();

	const At::AtlasStateData Expected = MakeFlight(WS);
	Atlas->SetDataForShot(Expected);
	TestTrue(TEXT("the subsystem holds the fake flight"), Atlas->GetData() == Expected);

	TStrongObjectPtr<UDragonSaveGame> Save(SS->BuildSave(World, DragonCore::Save::TestSaga, EDragonSaveKind::Manual, 0, EDragonSaveReason::Test, TEXT("atlas round trip")));
	DragonCore::Json Blob;
	FString Err;
	bool bOk = Save.IsValid() && Save->GetBlob(FName(DragonCore::Save::KeyAtlas), Blob, &Err);
	if (!TestTrue(TEXT("BuildSave has an Atlas blob"), bOk)) AddError(TEXT("GetBlob(Atlas): ") + Err);
	if (bOk && Blob.IsObject() && Blob.Size() == 0)
	{
		AddError(TEXT("BuildSave wrote {} for Atlas: UDragonSaveSubsystem does not capture the atlas yet (IMPL_M3 §8 J1)"));
		bOk = false;
	}

	if (bOk)
	{
		// A fresh saga's chart first, so nothing of the fake flight can survive except through the blob.
		Atlas->ResetForNewSaga();
		TestFalse(TEXT("a new saga's chart is blank"), Atlas->GetData() == Expected);
		TestFalse(TEXT("a new saga's chart is charcoal"), Atlas->IsInked());

		Atlas->RestoreData(Blob);
		const At::AtlasStateData& Got = Atlas->GetData();
		TestTrue(TEXT("GetData() after the load == before the save"), Got == Expected);
		TestEqual(TEXT("pins"), (int32)Got.Pins.All().size(), (int32)Expected.Pins.All().size());
		TestEqual(TEXT("next pin id"), Got.Pins.GetNextId(), Expected.Pins.GetNextId());
		TestTrue(TEXT("the track"), Got.Tracked == Expected.Tracked);
		TestEqual(TEXT("trail points"), (int32)Got.Breadcrumbs.Size(), (int32)Expected.Breadcrumbs.Size());
		TestTrue(TEXT("still inked"), Atlas->IsInked());

		// The veil: the restored grids compose to exactly what a codec pass of the live grids composes to.
		At::AtlasStateData Coded;
		std::string CErr;
		TestTrue(TEXT("the expected state survives its own codec"), At::AtlasStateData::FromJson(Expected.ToJson(), Coded, &CErr));
		TestTrue(TEXT("the veil after the load is the saved fog's veil"), FullVeil(Got) == FullVeil(Coded));
		TestTrue(TEXT("the explored grid is the saved one, texel for texel"), Got.Explored == Coded.Explored);
		TestTrue(TEXT("the sighted grid is the saved one, texel for texel"), Got.Sighted == Coded.Sighted);

		// The tracked pin is a waypoint again (an Ember marker in the world and on the compass).
		if (const UDragonMarkerSubsystem* M = UDragonMarkerSubsystem::Get(World))
		{
			const FDragonMarker* Mk = M->Find(UDragonAtlasSubsystem::TrackMarkerId());
			if (TestNotNull(TEXT("the atlas_track marker is back"), Mk))
			{
				TestTrue(TEXT("atlas_track is a Pin marker"), Mk->Kind == EDragonMarkerKind::Pin);
				TestEqual(TEXT("atlas_track's source"), Mk->Source, FName(TEXT("atlas")));
				TestTrue(TEXT("atlas_track sits on the pin"), FVector2D::Distance(FVector2D(Mk->PosM), FVector2D(1234.5, -987.25)) < 0.01);
			}
		}

		// A blob that does not read leaves a blank charcoal chart (never a crash).
		DragonCore::Json Bad = DragonCore::Json::MakeObject();
		Bad.Set("explored", DragonCore::Json("not a grid"));
		AddExpectedMessagePlain(TEXT("does not read"), ELogVerbosity::Warning, EAutomationExpectedMessageFlags::Contains, 1);
		Atlas->RestoreData(Bad);
		TestTrue(TEXT("a bad blob gives a blank chart"), Atlas->GetData().Explored.CountAtLeast(1) == 0 && Atlas->GetData().Pins.All().empty());
		// {} (a save from before M3) is a blank charcoal chart.
		Atlas->RestoreData(DragonCore::Json::MakeObject());
		TestFalse(TEXT("{} is charcoal"), Atlas->IsInked());
	}

	Atlas->RestoreData(OriginalBlob);
	Atlas->SetDataForShot(Original);
	return true;
}

// --- Charcoal: Mór's ink takes over when the flag chart_inked is set ---------------------------------------------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonAtlasCharcoalTest, "DragonFlight.Atlas.Charcoal", DRAGON_ATLAS_TEST_FLAGS)

bool FDragonAtlasCharcoalTest::RunTest(const FString& Parameters)
{
	using namespace DragonAtlasTest;
	UWorld* World = FindGameWorld();
	UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	UDragonAtlasSubsystem* Atlas = GI ? GI->GetSubsystem<UDragonAtlasSubsystem>() : nullptr;
	UDragonWorldStateSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldStateSubsystem>() : nullptr;
	if (!Atlas || !WS)
	{
		AddError(TEXT("needs the running game (-game): no atlas or world state subsystem"));
		return false;
	}
	const FName Flag(TEXT("chart_inked"));
	const int32 OriginalFlag = WS->GetFlag(Flag);
	const At::AtlasStateData Original = Atlas->GetData();
	const DragonCore::Json OriginalBlob = Atlas->CaptureData();

	// Before the flag: the Ink style shows Mór's charcoal; Eagle is always Eagle.
	WS->SetFlag(Flag, 0);
	Atlas->ForceInked(false);
	TestFalse(TEXT("not inked"), Atlas->IsInked());
	TestTrue(TEXT("chart_inked 0: SheetFor(Ink) == Charcoal"), Atlas->SheetFor(EDragonChartStyle::Ink) == EDragonChartSheet::Charcoal);
	TestTrue(TEXT("SheetFor(Eagle) == Eagle"), Atlas->SheetFor(EDragonChartStyle::Eagle) == EDragonChartSheet::Eagle);
	TestFalse(TEXT("no reveal pending in charcoal"), Atlas->ConsumeInkReveal());

	// Ticking without the flag changes nothing.
	Atlas->Tick(1.1f);
	TestTrue(TEXT("still charcoal after a second without the flag"), Atlas->SheetFor(EDragonChartStyle::Ink) == EDragonChartSheet::Charcoal);

	// Set the flag, 1.1 s of game time: the 1 Hz check sees it.
	const uint32 SerialBefore = Atlas->GetSerial();
	WS->SetFlag(Flag, 1);
	Atlas->Tick(1.1f);
	TestTrue(TEXT("inked after the flag and 1.1 s"), Atlas->IsInked());
	TestTrue(TEXT("SheetFor(Ink) == Ink"), Atlas->SheetFor(EDragonChartStyle::Ink) == EDragonChartSheet::Ink);
	TestTrue(TEXT("the chart's serial moved"), Atlas->GetSerial() != SerialBefore);
	TestTrue(TEXT("the ink reveal is pending once"), Atlas->ConsumeInkReveal());
	TestFalse(TEXT("...and only once"), Atlas->ConsumeInkReveal());
	TestTrue(TEXT("the blob says inked"), Atlas->CaptureData().Get("inked").AsBool());

	WS->SetFlag(Flag, OriginalFlag);
	Atlas->RestoreData(OriginalBlob);
	Atlas->SetDataForShot(Original);
	return true;
}

#undef DRAGON_ATLAS_TEST_FLAGS

#endif
