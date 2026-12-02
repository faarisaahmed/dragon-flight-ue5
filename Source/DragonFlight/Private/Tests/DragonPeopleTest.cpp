#include "Misc/AutomationTest.h"
#include "DragonPeopleLibrary.h"
#include "DragonPersonAnim.h"
#include "Animation/AnimSequence.h"
#include "Engine/SkeletalMesh.h"
#include "Misc/Paths.h"

// DragonFlight.People.* (IMPL_People2 §8.3). Data and Logic need only the json (dev tree or package copy);
// Assets needs the -PeopleOnly import. Tools/mini.sh test DragonFlight.People

#if WITH_DEV_AUTOMATION_TESTS

// The repo's flags (DragonHuntTest.cpp DRAGON_HUNT_TEST_FLAGS): Tools/mini.sh test runs UnrealEditor -game,
// whose test context is ClientContext; EditorContext|EngineFilter alone would find 0 tests there.
#define DRAGON_PEOPLE_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace
{
	FDragonPeopleLibrary& Lib()
	{
		FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
		if (!L.IsReady() && !L.Load())
		{
			// the same order as the game (DragonPeopleLibrary.cpp PeopleJsonPath): the dev table first
			FString P = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/People/people_runtime.json"));
			if (!FPaths::FileExists(P)) P = FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("WorldData/People/people_runtime.json"));
			L.LoadDataOnly(P);   // ParseJson resets every container, so a second parse never duplicates
		}
		return L;
	}
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonPeopleDataTest, "DragonFlight.People.Data", DRAGON_PEOPLE_TEST_FLAGS)
bool FDragonPeopleDataTest::RunTest(const FString&)
{
	FDragonPeopleLibrary& L = Lib();
	TestTrue(TEXT("people_runtime.json parsed"), L.NumClips() > 0);
	// every SYS_Hunters §9.3 clip name DragonPersonAnim::ClipFor can return maps to clips that exist
	for (const TCHAR* S : { TEXT("idle"), TEXT("walk"), TEXT("run"), TEXT("look_scan"), TEXT("sit"), TEXT("eat"), TEXT("sleep"), TEXT("chat"),
		TEXT("work"), TEXT("tend"), TEXT("stoop"), TEXT("carry"), TEXT("guard"), TEXT("net_windup"), TEXT("net_throw"), TEXT("net_cast"),
		TEXT("horn_blow"), TEXT("point_shout"), TEXT("brace"), TEXT("rope_haul"), TEXT("lie_breathe"), TEXT("get_up"), TEXT("stagger"), TEXT("cower") })
	{
		const TArray<FName>* C = L.StateClips(FName(S));
		TestTrue(FString::Printf(TEXT("state %s has clips"), S), C && C->Num() > 0);
		if (C) for (const FName N : *C) TestNotNull(FString::Printf(TEXT("state %s clip %s"), S, *N.ToString()), L.Clip(N));
	}
	// every role has a body; every body's role set resolves; gaits have step cycles
	for (const TCHAR* R : { TEXT("lagleader"), TEXT("netthrower"), TEXT("thrownetter"), TEXT("hornman"), TEXT("watch"), TEXT("crew") })
		TestFalse(FString::Printf(TEXT("role %s has a body"), R), L.BodyForRole(FName(R), 7).IsNone() && L.IsReady());
	for (bool bF : { false, true })
		for (const FPeopleGait& G : L.Gaits(bF))
			for (const FName P : G.Points)
			{
				const FPeopleClip* C = L.Clip(P);
				TestTrue(FString::Printf(TEXT("gait point %s cycles"), *P.ToString()), C && C->IsCycle() && C->CycleT.Num() % 2 == 0);
			}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonPeopleLogicTest, "DragonFlight.People.Logic", DRAGON_PEOPLE_TEST_FLAGS)
bool FDragonPeopleLogicTest::RunTest(const FString&)
{
	using namespace DragonPeopleLogic;
	FDragonPeopleLibrary& L = Lib();
	const FPeopleClip* W = L.Clip(FName(TEXT("walk")));
	if (!TestNotNull(TEXT("walk"), W)) return false;
	// phase <-> time round trip and the plants (even = left)
	for (double S = 0.0; S < 4.0; S += 0.37)
		TestNearlyEqual(TEXT("phase round trip"), TimeToPhase(*W, PhaseToTime(*W, S)), FMath::Fmod(S, (double)W->CycleT.Num()), 1e-3);
	TestNearlyEqual(TEXT("S=0 is the first left plant"), PhaseToTime(*W, 0.0), W->CycleT[0], 1e-4f);
	// stride matching: inside a gait's range the blend's own speed is V (rate 1, warp 1); outside,
	// rate x warp x natural speed is V within the windows (people_logic.py: the sim measured 0.5-2 cm/s
	// mid-stance slide for walks at these settings)
	const FPeopleBody* B = L.Body(FName(TEXT("tiund_netthrower")));
	if (!TestNotNull(TEXT("netthrower body"), B)) return false;
	for (float V : { 0.6f, 1.25f, 1.45f, 1.7f, 2.0f })
	{
		TArray<FName, TInlineAllocator<4>> Pts;
		GaitPoints(*B, PickGait(*B, V, 0), Pts);
		const FLocoBlend Lb = BlendForSpeed(*B, Pts, V);
		float Nat = 0.f;
		for (int32 k = 0; k < Lb.Num; ++k) Nat += Lb.Weight[k] * ClipSpeed(*B, Lb.Clip[k]);
		if (Lb.Num == 2) Nat = V;
		TestNearlyEqual(FString::Printf(TEXT("stride match at %.2f m/s"), V), Nat * Lb.Rate * Lb.Warp, V, V * 0.02f + (Lb.Warp <= L.WarpMin + 1e-3f || Lb.Warp >= L.WarpMax - 1e-3f ? 1.f : 0.f));
	}
	// gaits switch up with the speed and back with hysteresis
	const int32 G1 = PickGait(*B, 3.0f, 0), G2 = PickGait(*B, 4.5f, G1), G3 = PickGait(*B, 2.0f, G2), G4 = PickGait(*B, 1.0f, G3);
	TestTrue(TEXT("walk -> jog -> run -> back down"), G1 >= 1 && G2 >= G1 && G3 <= G2 && G4 == 0);
	// the knock-down lands exactly on the gameplay end, contiguous, for short, long and sprawled knocks
	for (const float Total : { 45.f, 60.f, 75.f, 3.0f })
	{
		TArray<FKnockStep, TInlineAllocator<8>> K;
		KnockSchedule(Total, 2.2f, 1234u, Total < 10.f, K);
		if (!TestTrue(TEXT("schedule"), K.Num() >= 2)) continue;
		TestNearlyEqual(TEXT("ends with the get-up"), K.Last().End, Total + 2.2f, 1e-3f);
		TestEqual(TEXT("last is get_up"), K.Last().Clip, FName(TEXT("get_up")));
		TestEqual(TEXT("first is fall_back"), K[0].Clip, FName(TEXT("fall_back")));
		for (int32 i = 1; i < K.Num(); ++i) TestNearlyEqual(TEXT("contiguous"), K[i].Start, K[i - 1].End, 1e-3f);
	}
	return true;
}

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonPeopleAssetsTest, "DragonFlight.People.Assets", DRAGON_PEOPLE_TEST_FLAGS)
bool FDragonPeopleAssetsTest::RunTest(const FString&)
{
	FDragonPeopleLibrary& L = FDragonPeopleLibrary::Get();
	if (!L.Load())
	{
		AddWarning(TEXT("people assets not imported (Tools/mini.sh builder people -PeopleOnly): skipped"));
		return true;
	}
	TestNotNull(TEXT("skeleton"), L.GetSkeleton());
	// the solved axes are a signed permutation with forward and up perpendicular
	TestNearlyEqual(TEXT("fwd . up"), (float)FVector::DotProduct(L.FwdCS(), L.UpCS()), 0.f, 1e-4f);
	TestNearlyEqual(TEXT("|fwd|"), (float)L.FwdCS().Size(), 1.f, 1e-4f);
	for (int32 i = 0; i < L.NumClips(); ++i)
	{
		const UAnimSequence* S = L.Sequence(i);
		TestTrue(FString::Printf(TEXT("clip %s imported"), *L.ClipAt(i).Name.ToString()), S != nullptr);
		if (S) TestNearlyEqual(FString::Printf(TEXT("clip %s length"), *L.ClipAt(i).Name.ToString()), S->GetPlayLength(), L.ClipAt(i).Seconds, 0.05f);
	}
	for (const TCHAR* Bd : { TEXT("tiund_lagleader"), TEXT("tiund_netthrower"), TEXT("tiund_thrownetter"), TEXT("tiund_hornman"), TEXT("tiund_smokeman"),
		TEXT("tiund_watch"), TEXT("islander_woman"), TEXT("islander_oldman"), TEXT("islander_gaelwoman") })
	{
		const USkeletalMesh* M = L.BodyMesh(FName(Bd));
		if (TestNotNull(FString::Printf(TEXT("body %s"), Bd), M))
		{
			TestEqual(FString::Printf(TEXT("body %s LODs"), Bd), M->GetLODNum(), 3);
			TestNull(FString::Printf(TEXT("body %s has no physics asset"), Bd), M->GetPhysicsAsset());
		}
	}
	return true;
}

#endif
