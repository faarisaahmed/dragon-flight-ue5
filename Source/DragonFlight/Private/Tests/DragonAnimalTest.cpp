#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHoard.h"
#include "DragonIds.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonApproachCore.h"
#include "Core/DragonFlockCore.h"
#include "Core/DragonJson.h"
#include "Core/DragonLairCore.h"
#include "Core/DragonPerchCore.h"
#include "Misc/AutomationTest.h"
#include "Misc/Paths.h"
#include <string>
#include <vector>

// DragonFlight.Animal.* (IMPL_M4 §11.8): the M4b data the game reads at run time, through the UE-side paths the actors
// use (Data/ first, Content/WorldData for a package), and the strings it says through FDragonStrings. The rules
// themselves are Tests/Core/test_animal.cpp's; these check that what ships agrees with them.
// Run on the mini: Tools/mini.sh test DragonFlight.Animal animal.

#if WITH_DEV_AUTOMATION_TESTS

#define DRAGON_ANIMAL_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace DragonAnimalTest
{
	bool ReadFirst(FAutomationTestBase& T, std::initializer_list<FString> Paths, DragonCore::Json& Out)
	{
		for (const FString& P : Paths)
		{
			std::string Text, Err;
			if (!DragonBridge::ReadFileUtf8(FPaths::ConvertRelativePathToFull(P), Text)) continue;
			if (DragonCore::Json::Parse(Text, Out, &Err)) return true;
			T.AddError(FString::Printf(TEXT("%s: %s"), *P, *DragonBridge::ToF(Err)));
			return false;
		}
		T.AddError(TEXT("none of the paths is readable"));
		return false;
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonAnimalDataTest, "DragonFlight.Animal.Data", DRAGON_ANIMAL_TEST_FLAGS)

bool FDragonAnimalDataTest::RunTest(const FString& Parameters)
{
	// Species.json: the three species, with the skittish reaches ordered.
	DragonCore::Json Sp;
	if (DragonAnimalTest::ReadFirst(*this, { FPaths::ProjectDir() / TEXT("Data/Wildlife/Species.json"), FPaths::ProjectContentDir() / TEXT("WorldData/Species.json") }, Sp))
	{
		std::vector<DragonCore::Flock::Species> All;
		std::string Err;
		TestTrue(TEXT("Species.json loads"), DragonCore::Flock::LoadSpecies(Sp, All, &Err));
		for (const char* Id : { "gannet", "kittiwake", "herring" })
		{
			const DragonCore::Flock::Species* S = DragonCore::Flock::FindSpecies(All, Id);
			if (!TestNotNull(*FString::Printf(TEXT("species %hs"), Id), S)) continue;
			TestTrue(*FString::Printf(TEXT("%hs: alert reach beyond the flee reach"), Id), S->Watch.AlertM >= S->Watch.FleeM);
		}
		TestTrue(TEXT("colonies are named"), Sp.Get("groups").Get("colonies").Size() > 0);
	}
	// LairKit.json: every lair's variant, with pieces, a bed and eight shelf sockets.
	DragonCore::Json Kit;
	if (DragonAnimalTest::ReadFirst(*this, { FPaths::ProjectDir() / TEXT("Data/World/LairKit.json"), FPaths::ProjectContentDir() / TEXT("WorldData/LairKit.json") }, Kit))
		for (const DragonCore::Lair::LairDef& D : DragonCore::Lair::All())
		{
			const DragonCore::Json& V = Kit.Get("variants").Get(D.Variant);
			if (!TestTrue(*FString::Printf(TEXT("variant %hs for %hs"), D.Variant, D.Id), V.IsObject())) continue;
			TestTrue(*FString::Printf(TEXT("%hs has rock pieces"), D.Variant), V.Get("pieces").Size() >= 8);
			TestEqual(*FString::Printf(TEXT("%hs bed"), D.Variant), (int32)V.Get("bed").Size(), 4);
			TestEqual(*FString::Printf(TEXT("%hs shelf sockets"), D.Variant), (int32)V.Get("shelf").Size(), DragonCore::Lair::ShelfSockets);
			for (size_t i = 0; i < V.Get("pieces").Size(); ++i)
			{
				const DragonCore::Json& P = V.Get("pieces").At(i);
				TestEqual(TEXT("a piece's matrix has 16 numbers"), (int32)P.Get("m").Size(), 16);
				TestTrue(TEXT("a piece names a /Game mesh"), DragonBridge::ToF(P.Str("mesh")).StartsWith(TEXT("/Game/World/Models/")));
			}
		}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonAnimalStringsTest, "DragonFlight.Animal.Strings", DRAGON_ANIMAL_TEST_FLAGS)

bool FDragonAnimalStringsTest::RunTest(const FString& Parameters)
{
	FDragonStrings::Load();
	auto Has = [this](const std::string& Key)
	{
		TestNotNull(*FString::Printf(TEXT("string %s"), *DragonBridge::ToF(Key)), FDragonStrings::Find(FName(*DragonBridge::ToF(Key))));
	};
	for (const char* Pool : { "harbour", "hall", "croft", "fowler", "market", "gaelic", "tithe" })
		for (int32 i = 1; i <= DragonCore::Perch::PoolSize(Pool); ++i) Has(DragonCore::Perch::LineKey(Pool, i));
	for (const bool bAlarm : { false, true })
		for (int32 i = 1; i <= DragonCore::Perch::BarkSize(bAlarm); ++i) Has(DragonCore::Perch::BarkKey(bAlarm, i));
	Has("ui.listen.hush");
	for (const DragonCore::Lair::HoardItem& I : DragonCore::Lair::Catalogue())
		for (int32 L = 0; L < 4; ++L) Has(DragonCore::Lair::ItemKey(I.Id, L));
	// The Hoard page's items: names and memories resolve (an override, no world needed).
	TArray<DragonHoard::FItem> Items;
	const TArray<FName> Two = { FName(TEXT("hoard_falcon_bell")), FName(TEXT("hoard_tarpot_lid")) };
	DragonHoard::GetHeld(nullptr, Items, &Two);
	if (TestEqual(TEXT("two keepsakes"), Items.Num(), 2))
	{
		TestEqual(TEXT("shelf order: the lid first"), Items[0].Id, FName(TEXT("hoard_tarpot_lid")));
		TestFalse(TEXT("the lid has a memory"), Items[0].Lines[0].IsEmpty());
		TestEqual(TEXT("the bell's socket"), Items[1].Socket, 1);
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonAnimalApproachTest, "DragonFlight.Animal.Approach", DRAGON_ANIMAL_TEST_FLAGS)

bool FDragonAnimalApproachTest::RunTest(const FString& Parameters)
{
	// The skittish rule as the islanders' watcher uses it (UE build of the core: same answers as Tests/Core).
	const DragonCore::Approach::Observer Mor = DragonCore::Approach::Islander();
	DragonCore::Approach::Stimulus Creep;
	Creep.SpeedMS = 1.2; Creep.bCrouched = true; Creep.ClosingMS = 1.2; Creep.DistM = 16.0;
	TestTrue(TEXT("a crouched creep does not bolt her at 16 m"), DragonCore::Approach::Classify(Mor, Creep) != DragonCore::Approach::Level::Flee);
	DragonCore::Approach::Stimulus Fast;
	Fast.bAirborne = true; Fast.SpeedMS = 60.0; Fast.ClosingMS = 60.0; Fast.DistM = 110.0;
	TestTrue(TEXT("a fast run in bolts her at 110 m"), DragonCore::Approach::Classify(Mor, Fast) == DragonCore::Approach::Level::Flee);
	return true;
}

#endif
