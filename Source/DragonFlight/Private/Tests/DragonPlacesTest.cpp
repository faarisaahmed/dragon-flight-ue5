#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonPlacesSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include "Core/DragonPlacesCore.h"
#include "Core/DragonRegard.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "Misc/AutomationTest.h"
#include "Misc/Paths.h"
#include <string>
#include <vector>

// DragonFlight.Places.Load (IMPL_M3 §7.5). Run on the mini: Tools/mini.sh test DragonFlight.Places places.
// It builds its own index from the runtime data folder (UDragonWorldSubsystem::DataDir(): Content/WorldData,
// else Data/World), so it needs no world; when a game is running it also checks the live subsystem agrees.
// Needs the M3 bake (Settlements.json and Places.json beside World.json: IMPL_M3 §9.1, CopyRuntimeData).

#if WITH_DEV_AUTOMATION_TESTS

// If UE 5.8 ever rejects this OR of enum-class flags, the fallback is
//   EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter
#define DRAGON_PLACES_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace DragonPlacesTest
{
	bool ReadJson(FAutomationTestBase& T, const FString& Path, DragonCore::Json& Out)
	{
		std::string Text, Err;
		if (!T.TestTrue(*FString::Printf(TEXT("%s is readable"), *Path), FPaths::FileExists(Path) && DragonBridge::ReadFileUtf8(Path, Text)))
			return false;
		if (!DragonCore::Json::Parse(Text, Out, &Err))
		{
			T.AddError(FString::Printf(TEXT("%s: %s"), *Path, *DragonBridge::ToF(Err)));
			return false;
		}
		return true;
	}

	/** The running game's places subsystem (Game or PIE), nullptr in a bare editor. */
	const UDragonPlacesSubsystem* LiveSubsystem()
	{
		if (!GEngine) return nullptr;
		for (const FWorldContext& Ctx : GEngine->GetWorldContexts())
		{
			if ((Ctx.WorldType == EWorldType::Game || Ctx.WorldType == EWorldType::PIE) && Ctx.World())
				if (const UGameInstance* GI = Ctx.World()->GetGameInstance()) return GI->GetSubsystem<UDragonPlacesSubsystem>();
		}
		return nullptr;
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonPlacesLoadTest, "DragonFlight.Places.Load", DRAGON_PLACES_TEST_FLAGS)

bool FDragonPlacesLoadTest::RunTest(const FString& Parameters)
{
	using namespace DragonPlacesTest;
	namespace P = DragonCore::Places;
	const FString Dir = UDragonWorldSubsystem::DataDir();
	AddInfo(TEXT("data: ") + Dir);
	DragonCore::Json World, Settlements, PlacesDoc;
	if (!ReadJson(*this, Dir / TEXT("World.json"), World)) return false;
	if (!ReadJson(*this, Dir / TEXT("Settlements.json"), Settlements)) return false;
	if (!ReadJson(*this, Dir / TEXT("Places.json"), PlacesDoc)) return false;

	P::Index Idx;
	std::string Err;
	if (!TestTrue(TEXT("the index loads"), Idx.Load(&Settlements, &PlacesDoc, World, &Err)))
	{
		AddError(DragonBridge::ToF(Err));
		return false;
	}
	TestEqual(TEXT("no bad entries"), Idx.Warnings(), 0);
	TestEqual(TEXT("every World.json plot indexed"), static_cast<int32>(Idx.GetPlots().size()), static_cast<int32>(World.Get("village").Size()));

	// the 12 Regard communities, each at its DragonCore::SettlementIds index
	for (int32 i = 0; i < DragonCore::NumSettlements; ++i)
	{
		const P::Settlement* S = Idx.FindSettlement(DragonCore::SettlementIds[i]);
		if (!TestNotNull(*FString::Printf(TEXT("settlement %s"), ANSI_TO_TCHAR(DragonCore::SettlementIds[i])), S)) continue;
		TestEqual(*FString::Printf(TEXT("%s regard index"), ANSI_TO_TCHAR(DragonCore::SettlementIds[i])), S->RegardIndex, i);
		TestTrue(*FString::Printf(TEXT("%s has a radius"), ANSI_TO_TCHAR(DragonCore::SettlementIds[i])), S->RadiusM > 0.0);
	}

	// Varðvík's square (Naust-torg, the plot vardvik_layout.py tags; else any of its squares) is in Varðvík
	std::vector<const P::Plot*> Plots;
	Idx.PlotsOf("place_vardvik", Plots);
	TestTrue(TEXT("Vardvik has its plots"), Plots.size() >= 200u);   // (M3 round 2: ~250 after the ledge clearance)
	const P::Plot* Square = nullptr;
	for (const P::Plot* Pl : Plots)
	{
		if (Pl->LandmarkId == "place_naust_torg") { Square = Pl; break; }
		if (!Square && (Pl->Role == "square" || Pl->Kind == "square")) Square = Pl;
	}
	if (TestNotNull(TEXT("a Vardvik square"), Square))
	{
		const P::Settlement* At = Idx.SettlementAt(Square->PosM.X, Square->PosM.Y);
		if (TestNotNull(TEXT("SettlementAt Vardvik's square"), At))
			TestEqual(TEXT("SettlementAt Vardvik's square is Vardvik"), DragonBridge::ToF(At->Id), FString(TEXT("place_vardvik")));
	}

	// perches near Varðfell (the fell behind the village, -60, -3480)
	std::vector<const P::Place*> Near;
	Idx.Query(-60.0, -3480.0, 1500.0, P::KindBit(P::Kind::Perch) | P::KindBit(P::Kind::Viewpoint), Near);
	TestTrue(TEXT("Query finds perches near Vardfell"), !Near.empty());
	bool bSorted = true;
	const DragonCore::Vec3 Fell(-60.0, -3480.0, 0.0);
	for (size_t i = 1; i < Near.size(); ++i)
		bSorted &= DragonCore::Dist2D(Near[i - 1]->PosM, Fell) <= DragonCore::Dist2D(Near[i]->PosM, Fell);
	TestTrue(TEXT("Query is nearest first"), bSorted);

	// the counts IMPL_M3 §6.3 promises, and the two fires of Varðvík
	TestTrue(TEXT(">= 400 perches"), Idx.CountOf(P::Kind::Perch) >= 400u);
	TestEqual(TEXT("one viewpoint per island"), static_cast<int32>(Idx.CountOf(P::Kind::Viewpoint)), static_cast<int32>(World.Get("islands").Size()));
	TestEqual(TEXT("20 picture stones"), static_cast<int32>(Idx.CountOf(P::Kind::PictureStone)), 20);
	TestEqual(TEXT("3 story lairs"), static_cast<int32>(Idx.CountOf(P::Kind::StoryLair)), 3);
	if (const P::Place* Mor = Idx.FindPlace("cairn_vardfell"); TestNotNull(TEXT("Mor's cairn"), Mor))
		TestTrue(TEXT("Mor's cairn starts lit"), Mor->Has(P::Flag::Lit) && Mor->FireHeightM > 0.0);
	if (const P::Place* Aus = Idx.FindPlace("place_austrvarda"); TestNotNull(TEXT("Austrvarda"), Aus))
		TestTrue(TEXT("Austrvarda is cold, with a fire basket"), !Aus->Has(P::Flag::Lit) && Aus->FireHeightM > 30.0);

	// the running game's subsystem read the same files
	if (const UDragonPlacesSubsystem* Live = LiveSubsystem())
	{
		TestTrue(TEXT("live subsystem loaded"), Live->IsLoaded() && Live->HasM3Data());
		TestEqual(TEXT("live place count"), static_cast<int32>(Live->GetIndex().GetPlaces().size()), static_cast<int32>(Idx.GetPlaces().size()));
		if (Square)
			TestTrue(TEXT("live SettlementAt"), Live->SettlementAt(FVector(Square->PosM.X, Square->PosM.Y, 0.0)) == FName(TEXT("place_vardvik")));
	}
	else
	{
		AddInfo(TEXT("no running game: the live subsystem was not compared"));
	}
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS
