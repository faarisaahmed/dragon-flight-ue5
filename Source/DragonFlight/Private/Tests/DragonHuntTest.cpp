#include "DragonHuntVerify.h"
#include "DragonFlight.h"
#include "DragonCaptivity.h"
#include "DragonCoreBridge.h"
#include "DragonGameInstance.h"
#include "DragonHuntEncounter.h"
#include "DragonHuntStructure.h"
#include "DragonHuntSubsystem.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
#include "DragonSaveGame.h"
#include "Core/DragonSaveBlob.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"
#include "UObject/StrongObjectPtr.h"
#include "Core/DragonHuntState.h"
#include "Core/DragonJson.h"
#include "Core/DragonPerception.h"
#include "Engine/Engine.h"
#include "Engine/World.h"
#include "Misc/AutomationTest.h"
#include "Misc/Paths.h"
#include <cmath>
#include <string>
#include <vector>

// DragonFlight.Hunt.* (IMPL_M2 §8.8). Run on the mini: Tools/mini.sh test DragonFlight.Hunt hunt.
// Data and Save need the running game (-game) with the camp spawned; Perception and Golden need no world.
// The same checks without the automation controller: Tools/mini.sh game selftest -HuntSelfTest.

#if WITH_DEV_AUTOMATION_TESTS

// If UE 5.8 ever rejects this OR of enum-class flags, the fallback is
//   EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter
#define DRAGON_HUNT_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace DragonHuntTest
{
	namespace HP = DragonCore::Hunt::Perception;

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

	/** Data/Hunt/<File> in the dev tree, else Content/WorldData/Hunt/<File> (a package). */
	FString DataPath(const TCHAR* File)
	{
		const FString Dev = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Hunt") / File);
		if (FPaths::FileExists(Dev)) return Dev;
		return FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("WorldData/Hunt") / File);
	}

	/** The first term of the expected row that differs by more than 1e-4 (empty: none). Same terms as test_perception. */
	FString CaseDiff(const DragonCore::Json& E, const HP::CaseResult& R)
	{
		const DragonCore::Json& BgSky = E.Get("bgSky");
		if (!BgSky.IsBool() || BgSky.AsBool() != R.Los.bBgSky) return TEXT("bgSky");
		struct FTerm { const char* Key; double Got; };
		const FTerm Terms[] =
		{
			{ "trans", R.Los.Trans }, { "bgLum", R.Los.BgLum }, { "silhouette", R.Terms.Silhouette },
			{ "range", R.Terms.Range }, { "fov", R.Terms.Fov }, { "near", R.Terms.Near }, { "heard", R.Terms.Heard },
			{ "seen", R.Terms.Seen }, { "vis", R.Terms.Vis }, { "aware1s", R.Aware1s }, { "exposure", R.Exposure }
		};
		for (const FTerm& T : Terms)
		{
			const DragonCore::Json& V = E.Get(T.Key);
			if (!V.IsNumber() || std::fabs(V.AsNumber() - T.Got) > 1e-4)
				return FString::Printf(TEXT("%s expected %.6f got %.6f"), ANSI_TO_TCHAR(T.Key), V.AsNumber(), T.Got);
		}
		return FString();
	}

	/** Spot ids of a camp, for the reference checks. */
	bool HasSpot(const FHuntCampDef& C, FName Id) { return C.FindSpot(Id) != nullptr; }
}

// --- Data: Hunt.json parsed, the camp spawned, every reference resolves -------------------------------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonHuntDataTest, "DragonFlight.Hunt.Data", DRAGON_HUNT_TEST_FLAGS)

bool FDragonHuntDataTest::RunTest(const FString& Parameters)
{
	using namespace DragonHuntTest;
	UWorld* World = FindGameWorld();
	UDragonHuntSubsystem* Hunt = World ? UDragonHuntSubsystem::Get(World) : nullptr;
	if (!Hunt)
	{
		AddError(TEXT("needs the running game (-game): no hunt subsystem found"));
		return false;
	}
	if (UDragonHuntSubsystem::IsHuntDisabled())
	{
		AddError(TEXT("the hunt is off (-NoHunt or Hunt.Off)"));
		return false;
	}
	const FHuntWorldDef& Def = Hunt->GetWorldDef();
	TestTrue(TEXT("Hunt.json has a version"), Def.Version >= 1);
	if (!TestTrue(TEXT("Hunt.json has a camp"), Def.Camps.Num() > 0)) return false;

	int32 DefPeople = 0, DefStructures = 0;
	for (const FHuntCampDef& C : Def.Camps)
	{
		DefPeople += C.People.Num();
		DefStructures += C.Structures.Num();
		// (M6b) camp_ketill has no drag-road: its watch only calls and points; a camp that names a road must have it
		if (!C.Road.IsNone()) TestTrue(*FString::Printf(TEXT("%s: its road %s exists"), *C.Id.ToString(), *C.Road.ToString()), Def.FindRoad(C.Road) != nullptr);
		TSet<FName> Ids;
		for (const FHuntSpot& S : C.Spots)
		{
			TestFalse(*FString::Printf(TEXT("%s: spot id %s is unique"), *C.Id.ToString(), *S.Id.ToString()), Ids.Contains(S.Id));
			Ids.Add(S.Id);
			TestTrue(*FString::Printf(TEXT("%s: spot %s within the camp"), *C.Id.ToString(), *S.Id.ToString()), FVector::Dist2D(S.PosM, C.CentreM) <= C.RadiusM + 1.0);
		}
		for (const FHuntPersonDef& P : C.People)
		{
			if (!P.Bed.IsNone()) TestTrue(*FString::Printf(TEXT("%s: bed %s resolves"), *P.Id.ToString(), *P.Bed.ToString()), HasSpot(C, P.Bed));
			if (!P.Post.IsNone()) TestTrue(*FString::Printf(TEXT("%s: post %s resolves"), *P.Id.ToString(), *P.Post.ToString()), HasSpot(C, P.Post));
		}
		for (const TPair<FName, FName>& L : C.Links)
			TestTrue(*FString::Printf(TEXT("%s: link %s-%s resolves"), *C.Id.ToString(), *L.Key.ToString(), *L.Value.ToString()), HasSpot(C, L.Key) && HasSpot(C, L.Value));
		for (const FHuntSpot& S : C.Spots)
			if (!S.Structure.IsNone())
			{
				bool bFound = false;
				for (const FHuntStructureDef& St : C.Structures) bFound |= St.Id == S.Structure;
				TestTrue(*FString::Printf(TEXT("%s: spot %s's structure %s resolves"), *C.Id.ToString(), *S.Id.ToString(), *S.Structure.ToString()), bFound);
			}
	}
	for (const FHuntRoadDef& R : Def.Roads)
	{
		TestTrue(*FString::Printf(TEXT("road %s has points"), *R.Id.ToString()), R.PointsM.Num() >= 2);
		TestTrue(*FString::Printf(TEXT("road %s's ford is a vertex"), *R.Id.ToString()), R.PointsM.IsValidIndex(R.FordIndex));
		TestTrue(*FString::Printf(TEXT("road %s has a length"), *R.Id.ToString()), R.LengthM > 0.f);
	}

	// Spawned: the records (the bench crowd may add more, never fewer) and the structures.
	TestTrue(TEXT("every person in Hunt.json has a record"), Hunt->GetPeople().Num() >= DefPeople);
	int32 Live = 0;
	for (const TWeakObjectPtr<ADragonHuntStructure>& S : Hunt->GetStructures()) if (S.IsValid()) ++Live;
	// (M6a) plus Lundr's site props (Data/Sites/lundr.json: the measuring camp and the gear)
	// (M6b) and the sites' own pieces outside the camps' defs (Hagey's frames and stake, the relay's cairns)
	TestEqual(TEXT("every structure in Hunt.json (and the site's props) is spawned"), Live, DefStructures + Hunt->GetSiteProps().Num() + Hunt->GetM6bStructureCount());
	TestNotNull(TEXT("the first camp has its cage cart"), Hunt->GetCart(Def.Camps[0].Id));
	AddInfo(FString::Printf(TEXT("camps=%d people=%d structures=%d roads=%d"), Def.Camps.Num(), Hunt->GetPeople().Num(), Live, Def.Roads.Num()));
	return true;
}

// --- Perception: the 40 reference cases in-engine (the same files the dev Mac's Tests/Core reads) --------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonHuntPerceptionTest, "DragonFlight.Hunt.Perception", DRAGON_HUNT_TEST_FLAGS)

bool FDragonHuntPerceptionTest::RunTest(const FString& Parameters)
{
	using namespace DragonHuntTest;
	std::string CasesText, ExpectedText;
	if (!DragonBridge::ReadFileUtf8(DataPath(TEXT("perception_cases.json")), CasesText) || !DragonBridge::ReadFileUtf8(DataPath(TEXT("perception_expected.json")), ExpectedText))
	{
		AddError(TEXT("Data/Hunt/perception_cases.json or perception_expected.json is missing: run Tools/hunt_reference.py (and mini.sh sync)"));
		return false;
	}
	DragonCore::Json CasesJ, ExpectedJ;
	std::string Err;
	std::vector<HP::Case> Cases;
	if (!TestTrue(TEXT("perception_cases.json parses"), DragonCore::Json::Parse(CasesText, CasesJ, &Err) && HP::ParseCases(CasesJ, Cases, &Err)))
	{
		AddError(DragonBridge::ToF(Err));
		return false;
	}
	if (!TestTrue(TEXT("perception_expected.json parses"), DragonCore::Json::Parse(ExpectedText, ExpectedJ, &Err) && ExpectedJ.Get("cases").IsArray()))
	{
		AddError(DragonBridge::ToF(Err));
		return false;
	}
	const DragonCore::Json& Exp = ExpectedJ.Get("cases");
	TestEqual(TEXT("40 cases"), (int32)Cases.size(), 40);
	TestEqual(TEXT("one expected row per case"), (int32)Exp.Size(), (int32)Cases.size());
	int32 Good = 0;
	for (const HP::Case& C : Cases)
	{
		const DragonCore::Json* E = nullptr;
		for (size_t i = 0; i < Exp.Size(); ++i)
			if (Exp[i].Str("name") == C.Name) { E = &Exp[i]; break; }
		const HP::CaseResult R = HP::RunCase(C);
		const FString Diff = E ? CaseDiff(*E, R) : FString(TEXT("no expected row"));
		if (Diff.IsEmpty()) ++Good;
		else AddError(FString::Printf(TEXT("DIFF %s: %s | %s"), *DragonBridge::ToF(C.Name), *Diff, *DragonBridge::ToF(HP::FormatRow(R))));
	}
	AddInfo(FString::Printf(TEXT("perception %d/%d"), Good, (int32)Cases.size()));
	return Good == (int32)Cases.size();
}

// --- Golden: free flight bit-identical to the golden written before the M2 flight edit ----------------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonHuntGoldenTest, "DragonFlight.Hunt.Golden", DRAGON_HUNT_TEST_FLAGS)

bool FDragonHuntGoldenTest::RunTest(const FString& Parameters)
{
	const FString Path = DragonFlightGolden::DefaultPath();
	if (!FPaths::FileExists(Path))
	{
		AddWarning(FString::Printf(TEXT("skipped: no golden at %s (Tools/mini.sh game golden_write -HuntSelfTest -FlightGoldenWrite, before the flight edit)"), *Path));
		return true;
	}
	// Two runs in one process agree (nothing in the model reads a clock or a global).
	TestTrue(TEXT("the golden run repeats in-process"), DragonFlightGolden::Run().Equals(DragonFlightGolden::Run(), ESearchCase::CaseSensitive));
	FString Diff;
	const bool bSame = DragonFlightGolden::Compare(Path, Diff);
	if (!bSame) AddError(TEXT("golden FAIL ") + Diff);
	return bSame;
}

// --- Save: the Hunt blob round-trips through the subsystem, and {} loads ---------------------------------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonHuntSaveTest, "DragonFlight.Hunt.Save", DRAGON_HUNT_TEST_FLAGS)

bool FDragonHuntSaveTest::RunTest(const FString& Parameters)
{
	using namespace DragonHuntTest;
	namespace H = DragonCore::Hunt;

	// The Core blob alone (no world needed).
	{
		H::HuntStateData Empty;
		std::string Err;
		TestTrue(TEXT("{} reads"), H::HuntStateData::FromJson(DragonCore::Json::MakeObject(), Empty, &Err));
		TestTrue(TEXT("{} is the default"), Empty == H::HuntStateData());
		H::HuntStateData Full;
		Full.Captures = 2;
		Full.Escapes = 1;
		Full.LastEscapeCamp = "camp_test";
		Full.LastEscapeMethod = "ford";
		Full.LastEscapeDay = 5;
		Full.Camps["camp_test"].bScouted = true;
		Full.Camps["camp_test"].RackBurntDay = 4;
		Full.Camps["camp_test"].NetsStock = 3;
		Full.Heat["isle_test"] = 1.5;
		H::HuntStateData Back;
		TestTrue(TEXT("a full blob reads back"), H::HuntStateData::FromJson(Full.ToJson(), Back, &Err));
		TestTrue(TEXT("a full blob round-trips"), Back == Full);
	}

	// Through the live subsystem: CaptureData -> RestoreData -> CaptureData, then put it all back.
	UWorld* World = FindGameWorld();
	UDragonHuntSubsystem* Hunt = World ? UDragonHuntSubsystem::Get(World) : nullptr;
	if (!Hunt || UDragonHuntSubsystem::IsHuntDisabled())
	{
		AddWarning(TEXT("no running game with a camp: the subsystem round trip was skipped (run with -game)"));
		return true;
	}
	const DragonCore::Json Original = Hunt->CaptureData();
	H::HuntStateData Before;
	std::string Err;
	TestTrue(TEXT("CaptureData is a valid blob"), H::HuntStateData::FromJson(Original, Before, &Err));

	H::HuntStateData Set = Before;
	Set.Captures = Before.Captures + 3;
	Set.Escapes = Before.Escapes + 2;
	Set.LastEscapeCamp = "camp_test";
	Set.LastEscapeMethod = "night";
	Set.LastEscapeDay = 7;
	Set.Heat["isle_test"] = 2.25;
	Hunt->RestoreData(Set.ToJson());
	H::HuntStateData Got;
	TestTrue(TEXT("CaptureData after RestoreData reads"), H::HuntStateData::FromJson(Hunt->CaptureData(), Got, &Err));
	TestEqual(TEXT("captures survive"), Got.Captures, Set.Captures);
	TestEqual(TEXT("escapes survive"), Got.Escapes, Set.Escapes);
	TestTrue(TEXT("the last escape survives"), Got.LastEscapeCamp == Set.LastEscapeCamp && Got.LastEscapeMethod == Set.LastEscapeMethod && Got.LastEscapeDay == Set.LastEscapeDay);
	TestTrue(TEXT("heat survives"), Got.Heat == Set.Heat);

	Hunt->RestoreData(DragonCore::Json::MakeObject());
	H::HuntStateData FromEmpty;
	TestTrue(TEXT("{} loads into the subsystem"), H::HuntStateData::FromJson(Hunt->CaptureData(), FromEmpty, &Err));
	TestEqual(TEXT("{} means no captures"), FromEmpty.Captures, 0);
	TestEqual(TEXT("{} means no escapes"), FromEmpty.Escapes, 0);

	Hunt->RestoreData(Original);   // the running game's own state back
	return true;
}

// --- LoadReset: a load in place ends the live hunt (captivity, nets, collapse) -----------------------------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonHuntLoadResetTest, "DragonFlight.Hunt.LoadReset", DRAGON_HUNT_TEST_FLAGS)

bool FDragonHuntLoadResetTest::RunTest(const FString& Parameters)
{
	using namespace DragonHuntTest;
	// A calm save, then each case is set up, the save applied in place (as the hub's Load does), and the
	// next frame checked: the cage must not take him back, nothing may stay on him, no collapse may pull
	// him back across the map. Nothing is written to disk.
	struct FState
	{
		int32 Step = 0;
		int32 Case = 0;
		double StartedAt = 0.0;
		TStrongObjectPtr<UDragonSaveGame> Save;
		FVector PosM = FVector::ZeroVector;
		bool bWasSaga = false;
	};
	TSharedRef<FState> St = MakeShared<FState>();
	St->StartedAt = FPlatformTime::Seconds();

	auto Step = [this, St]() -> bool
	{
		UWorld* World = FindGameWorld();
		UDragonHuntSubsystem* Hunt = World ? UDragonHuntSubsystem::Get(World) : nullptr;
		UDragonSaveSubsystem* SS = World && World->GetGameInstance() ? World->GetGameInstance()->GetSubsystem<UDragonSaveSubsystem>() : nullptr;
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		ADragonPawn* Pawn = PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
		UDragonRestraintComponent* Rc = Pawn ? Pawn->GetRestraint() : nullptr;
		UDragonCaptivity* Cap = Hunt ? Hunt->GetCaptivity() : nullptr;
		auto Finish = [&]() -> bool
		{
			if (UDragonGameInstance* GI = World ? Cast<UDragonGameInstance>(World->GetGameInstance()) : nullptr)
				if (!St->bWasSaga && GI->GetPlayMode() == EDragonPlayMode::Saga) GI->EndSaga();
			St->Save.Reset();
			return true;
		};
		if (UDragonHuntSubsystem::IsHuntDisabled())
		{
			AddWarning(TEXT("the hunt is off: nothing to reset"));
			return Finish();
		}
		if (St->Step == 0)
		{
			if (!Hunt || !SS || !Pawn || !Rc || !Cap || Hunt->GetPeople().Num() == 0)
			{
				if (FPlatformTime::Seconds() - St->StartedAt > 30.0) { AddError(TEXT("no game world with a camp and a dragon after 30 s (run it in -game)")); return Finish(); }
				return false;
			}
			if (UDragonGameInstance* GI = Cast<UDragonGameInstance>(World->GetGameInstance())) St->bWasSaga = GI->GetPlayMode() == EDragonPlayMode::Saga;
			Hunt->ResetLive(true, false);
			UDragonSaveGame* Save = SS->BuildSave(World, DragonCore::Save::TestSaga, EDragonSaveKind::Manual, 0, EDragonSaveReason::Test, TEXT("hunt load reset"));
			if (!Save) { AddError(TEXT("BuildSave failed")); return Finish(); }
			Save->Header.Saga = 0;   // applied as free flight: never switches this run into a saga
			St->Save.Reset(Save);
			St->PosM = Pawn->GetPosM();
			St->Step = 1;
			return false;
		}
		if (!Hunt || !SS || !Pawn || !Rc || !Cap || !St->Save.IsValid()) { AddError(TEXT("the world went away during the test")); return Finish(); }

		const TCHAR* CaseName[] = { TEXT("riding in the cage"), TEXT("netted far away"), TEXT("collapsing"), TEXT("in the last struggle") };
		if (St->Step == 1)
		{
			// Set the case up.
			switch (St->Case)
			{
			case 0:
				Cap->BeginCapture(0, Pawn->GetPosM());
				Cap->ChooseBreakFree();
				TestTrue(TEXT("case 0 set up: captive"), Pawn->IsCaptive());
				break;
			case 1:
				Pawn->PhotoGround(St->PosM + FVector(800.0, 0.0, 0.0), 0.f);
				Rc->DebugAdd(ERestraintKind::ThrowNet, ERestraintAttach::Body);
				Rc->DebugSetCondition(70.f, 40.f);
				TestTrue(TEXT("case 1 set up: bound"), Rc->GetBind() > 0.f);
				break;
			case 2:
				Pawn->PhotoPose(St->PosM + FVector(800.0, 0.0, 120.0), 0.f);
				Pawn->Collapse();
				TestTrue(TEXT("case 2 set up: collapsing"), Pawn->IsCollapsed());
				break;
			default:
				Rc->DebugAdd(ERestraintKind::ThrowNet, ERestraintAttach::Body);
				Rc->BeginStruggle();
				TestTrue(TEXT("case 3 set up: struggling"), Rc->IsStruggling());
				break;
			}
			St->Step = 2;
			return false;
		}
		if (St->Step == 2)
		{
			FString Err;
			if (!TestTrue(TEXT("ApplySave"), SS->ApplySave(St->Save.Get(), World, &Err))) { AddError(TEXT("ApplySave: ") + Err); return Finish(); }
			St->Step = 3;
			return false;
		}
		// A frame later (the pawn has ticked: a stale cage or collapse would have moved him by now).
		const FString C = CaseName[FMath::Clamp(St->Case, 0, 3)];
		const double Off = FVector::Dist(Pawn->GetPosM(), St->PosM);
		TestTrue(*FString::Printf(TEXT("%s: where the save has him (%.2f m off)"), *C, Off), Off <= 2.0);
		TestFalse(*(C + TEXT(": not captive")), Pawn->IsCaptive());
		TestTrue(*(C + TEXT(": no captivity")), Cap->GetPhase() == ECaptivityPhase::None);
		TestFalse(*(C + TEXT(": not collapsing")), Pawn->IsCollapsed());
		TestFalse(*(C + TEXT(": no struggle")), Rc->IsStruggling());
		TestEqual(*(C + TEXT(": bind 0")), Rc->GetBind(), 0.f);
		TestFalse(*(C + TEXT(": not hooded")), Rc->IsHooded());
		TestEqual(*(C + TEXT(": weariness fresh")), Rc->GetWeariness(), 0.f);
		TestFalse(*(C + TEXT(": no encounter")), Hunt->GetEncounter() && Hunt->GetEncounter()->IsActive());
		FString Why;
		TestFalse(*(C + TEXT(": the hunt does not block saving")), Hunt->IsSaveBlocked(&Why));
		if (ADragonCageCart* Cart = Hunt->GetCart(Hunt->GetWorldDef().Camps.Num() > 0 ? Hunt->GetWorldDef().Camps[0].Id : NAME_None))
			TestTrue(*(C + TEXT(": the cart is back in camp")), FVector::Dist2D(Cart->GetActorLocation() / 100.0, Cart->GetDef().PosM) < 1.0);
		if (++St->Case >= 4) return Finish();
		St->Step = 1;
		return false;
	};
	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(Step));
	return true;
}

#endif // WITH_DEV_AUTOMATION_TESTS
