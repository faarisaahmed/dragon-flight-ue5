#include "DragonSaveGame.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonGameInstance.h"
#include "DragonPawn.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonSaveBlob.h"
#include "Engine/Engine.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/AutomationTest.h"
#include "UObject/Package.h"
#include "UObject/StrongObjectPtr.h"

// DragonFlight.Save.* (IMPL_M1AB §8.2). Run on the mini: Tools/mini.sh test DragonFlight.Save save.
// Blobs, Migration and Dump need no world; Disk and InPlace need the running game (-game), whose
// world they find through GEngine's world contexts. Anything written goes to the test saga (9),
// which every test that touches the disk deletes again.

#if WITH_DEV_AUTOMATION_TESTS

// If UE 5.8 ever rejects this OR of enum-class flags, the fallback is
//   EAutomationTestFlags_ApplicationContextMask | EAutomationTestFlags::ProductFilter
#define DRAGON_SAVE_TEST_FLAGS (EAutomationTestFlags::ClientContext | EAutomationTestFlags::EditorContext | EAutomationTestFlags::ProductFilter)

namespace DragonSaveTest
{
	namespace DFSave = DragonCore::Save;

	FName BlobKey(const char* K) { return FName(K); }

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

	ADragonPawn* FindDragon(UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}

	/** A World blob with every member away from its default. */
	DFSave::WorldStateData MakeWorld()
	{
		DFSave::WorldStateData W;
		W.Day = 3;
		W.Hours = 7.25;
		W.PlaytimeS = 812.5;
		W.Weather = 5;
		W.bAutoWeather = false;
		W.WeatherLock = 5;
		W.ChapterId = "ch00_test";
		W.SeasonShift = 0.5;
		W.Regard.Add(0, 12.5);
		W.Regard.Add(2, -30.0);
		W.Regard.Add(11, 60.0);
		W.Flags["test_cairn_found"] = 1;
		W.Flags["test_count"] = -4;
		W.Hoard.insert("hoard_test_feather");
		W.Discovered.insert("isle_vardey");
		W.Discovered.insert("place_vardvik");
		W.bHasPose = true;
		W.Pose.PosM = DragonCore::Vec3(120.5, -5300.25, 64.0);
		W.Pose.YawDeg = 90.0;
		W.Pose.bGrounded = true;
		W.Pose.bSwimming = false;
		return W;
	}

	/** A Story blob with every member away from its default. */
	DFSave::StoryStateData MakeStory()
	{
		DFSave::StoryStateData S;
		S.bActive = true;
		S.ChapterId = "ch00_test";
		S.BeatId = "b04_recon";
		S.BeatTimeS = 12.4;
		DragonCore::Json Marked = DragonCore::Json::MakeArray();
		Marked.Push(DragonCore::Json(true));
		Marked.Push(DragonCore::Json(false));
		DragonCore::Json Dwell = DragonCore::Json::MakeArray();
		Dwell.Push(DragonCore::Json(0.0));
		Dwell.Push(DragonCore::Json(0.6));
		S.BeatLocal = DragonCore::Json::MakeObject();
		S.BeatLocal.Set("marked", Marked);
		S.BeatLocal.Set("dwell", Dwell);
		S.BeatLocal.Set("hint", DragonCore::Json(1));
		S.BeatLocal.Set("fallbackDone", DragonCore::Json(false));
		S.Visited = { "b01_inspect", "b02_search", "b03_approach", "b04_recon" };
		S.Choices["b05_choice"] = "north";
		S.Said.insert("d.test.001");
		S.ScenesSeen.insert("test_scene");
		S.Journal.insert("j.test_runner");
		S.bComplete = false;
		S.EndingId = "end_test";
		return S;
	}

	DragonCore::Json MakeOther(int N)
	{
		DragonCore::Json J = DragonCore::Json::MakeObject();
		J.Set("test", DragonCore::Json(N));
		return J;
	}

	/** A save with a non-default header (whole seconds, so it also survives the dump's unix time) and every blob filled. */
	UDragonSaveGame* MakeFullSave()
	{
		UDragonSaveGame* S = NewObject<UDragonSaveGame>(GetTransientPackage());
		FDragonSaveHeader& H = S->Header;
		H.Saga = DFSave::TestSaga;
		H.Kind = EDragonSaveKind::Manual;
		H.Index = 3;
		H.Reason = EDragonSaveReason::Test;
		H.Label = TEXT("before the cairn ð"); // a non-ASCII letter: the UTF-8 round trip
		H.ChapterId = TEXT("ch00_test");
		H.BeatId = TEXT("b04_recon");
		H.ChapterTitle = TEXT("The Test Chapter");
		H.RegionId = TEXT("isle_vardey");
		H.Day = 3;
		H.Hours = 7.25f;
		H.PlaytimeSeconds = 812.5f;
		H.RealDate = FDateTime(2026, 11, 30, 12, 34, 56);
		H.Difficulty = TEXT("gentle");
		H.CompletionPct = 12.5f;
		H.BuildId = TEXT("testbuild");
		for (int32 i = 0; i < 300; ++i) H.ThumbnailJpeg.Add(static_cast<uint8>((i * 7 + 3) & 0xFF));
		S->SetBlob(BlobKey(DFSave::KeyWorld), MakeWorld().ToJson());
		S->SetBlob(BlobKey(DFSave::KeyStory), MakeStory().ToJson());
		S->SetBlob(BlobKey(DFSave::KeyHunt), MakeOther(1));
		S->SetBlob(BlobKey(DFSave::KeyAtlas), MakeOther(2));
		S->SetBlob(BlobKey(DFSave::KeyNeeds), MakeOther(3));
		return S;
	}

	/** Compares two saves' blobs as JSON values (dumps re-write the text, so text equality is too strict there). */
	bool SameBlobValues(FAutomationTestBase& T, const UDragonSaveGame& A, const UDragonSaveGame& B, const TCHAR* What)
	{
		bool bOk = T.TestEqual(*FString::Printf(TEXT("%s: blob count"), What), B.Blobs.Num(), A.Blobs.Num());
		for (const TPair<FName, FDragonSaveBlob>& P : A.Blobs)
		{
			const FDragonSaveBlob* O = B.Blobs.Find(P.Key);
			if (!O)
			{
				T.AddError(FString::Printf(TEXT("%s: blob %s missing"), What, *P.Key.ToString()));
				bOk = false;
				continue;
			}
			bOk &= T.TestEqual(*FString::Printf(TEXT("%s: %s version"), What, *P.Key.ToString()), O->Version, P.Value.Version);
			DragonCore::Json JA, JB;
			const bool bParsed = DragonCore::Json::Parse(DragonBridge::ToStd(P.Value.Json), JA) && DragonCore::Json::Parse(DragonBridge::ToStd(O->Json), JB);
			bOk &= T.TestTrue(*FString::Printf(TEXT("%s: %s parses"), What, *P.Key.ToString()), bParsed);
			bOk &= T.TestTrue(*FString::Printf(TEXT("%s: %s same value"), What, *P.Key.ToString()), bParsed && JA == JB);
		}
		return bOk;
	}

	/** Header fields, real date and thumbnail. */
	bool SameHeader(FAutomationTestBase& T, const FDragonSaveHeader& A, const FDragonSaveHeader& B, bool bWithThumb, const TCHAR* What)
	{
		bool bOk = T.TestTrue(*FString::Printf(TEXT("%s: header fields"), What), A.ToCore() == B.ToCore());
		bOk &= T.TestTrue(*FString::Printf(TEXT("%s: real date"), What), A.RealDate == B.RealDate);
		if (bWithThumb) bOk &= T.TestTrue(*FString::Printf(TEXT("%s: thumbnail bytes"), What), A.ThumbnailJpeg == B.ThumbnailJpeg);
		return bOk;
	}

	UDragonSaveSubsystem* SaveSubsystem(UWorld* World)
	{
		UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
		return GI ? GI->GetSubsystem<UDragonSaveSubsystem>() : nullptr;
	}

	/** Shortest way round the clock between two hours. */
	double HourDelta(double A, double B)
	{
		double D = FMath::Fmod(FMath::Abs(A - B), 24.0);
		return D > 12.0 ? 24.0 - D : D;
	}
}

// --- DragonFlight.Save.Blobs: every blob and the header through UE's own save serialisation ---------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonSaveBlobsTest, "DragonFlight.Save.Blobs", DRAGON_SAVE_TEST_FLAGS)

bool FDragonSaveBlobsTest::RunTest(const FString& Parameters)
{
	using namespace DragonSaveTest;
	UDragonSaveGame* Save = MakeFullSave();
	TArray<uint8> Bytes;
	if (!TestTrue(TEXT("SaveGameToMemory"), UGameplayStatics::SaveGameToMemory(Save, Bytes))) return false;
	UDragonSaveGame* Back = Cast<UDragonSaveGame>(UGameplayStatics::LoadGameFromMemory(Bytes));
	if (!TestNotNull(TEXT("LoadGameFromMemory gives a UDragonSaveGame"), Back)) return false;

	TestEqual(TEXT("file version"), Back->FileVersion, Save->FileVersion);
	SameHeader(*this, Save->Header, Back->Header, true, TEXT("memory"));
	// Exact text too: UE's serialisation must not touch a blob.
	for (const TPair<FName, FDragonSaveBlob>& P : Save->Blobs)
	{
		const FDragonSaveBlob* O = Back->Blobs.Find(P.Key);
		if (!TestNotNull(*FString::Printf(TEXT("blob %s present"), *P.Key.ToString()), O)) continue;
		TestEqual(*FString::Printf(TEXT("blob %s version"), *P.Key.ToString()), O->Version, P.Value.Version);
		TestTrue(*FString::Printf(TEXT("blob %s text"), *P.Key.ToString()), O->Json.Equals(P.Value.Json, ESearchCase::CaseSensitive));
	}
	TestEqual(TEXT("blob count"), Back->Blobs.Num(), Save->Blobs.Num());

	// And they decode to the data that went in.
	DragonCore::Json J;
	FString Err;
	DFSave::WorldStateData W;
	if (TestTrue(TEXT("World GetBlob"), Back->GetBlob(BlobKey(DFSave::KeyWorld), J, &Err)))
		TestTrue(TEXT("World decodes equal"), DFSave::WorldStateData::FromJson(J, W) && W == MakeWorld());
	DFSave::StoryStateData S;
	if (TestTrue(TEXT("Story GetBlob"), Back->GetBlob(BlobKey(DFSave::KeyStory), J, &Err)))
		TestTrue(TEXT("Story decodes equal"), DFSave::StoryStateData::FromJson(J, S) && S == MakeStory());
	const char* Others[3] = { DFSave::KeyHunt, DFSave::KeyAtlas, DFSave::KeyNeeds };
	for (int32 i = 0; i < 3; ++i)
	{
		if (TestTrue(*FString::Printf(TEXT("%s GetBlob"), *DragonBridge::ToF(Others[i])), Back->GetBlob(BlobKey(Others[i]), J, &Err)))
			TestTrue(*FString::Printf(TEXT("%s equal"), *DragonBridge::ToF(Others[i])), J == MakeOther(i + 1));
	}
	if (!Err.IsEmpty()) AddInfo(TEXT("last GetBlob error: ") + Err);
	return true;
}

// --- DragonFlight.Save.Migration: World v0 -> v1, and a blob from the future refused -----------------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonSaveMigrationTest, "DragonFlight.Save.Migration", DRAGON_SAVE_TEST_FLAGS)

bool FDragonSaveMigrationTest::RunTest(const FString& Parameters)
{
	using namespace DragonSaveTest;
	UDragonSaveGame* Save = NewObject<UDragonSaveGame>(GetTransientPackage());
	FDragonSaveBlob V0;
	V0.Version = 0;
	V0.Json = DragonBridge::ToF(DFSave::WorldV0Example().Dump());
	Save->Blobs.Add(BlobKey(DFSave::KeyWorld), V0);

	DragonCore::Json J;
	FString Err;
	if (TestTrue(TEXT("World v0 is readable"), Save->GetBlob(BlobKey(DFSave::KeyWorld), J, &Err)))
	{
		DFSave::WorldStateData W;
		std::string E;
		TestTrue(TEXT("upgraded World decodes"), DFSave::WorldStateData::FromJson(J, W, &E));
		TestTrue(TEXT("upgraded World equals WorldV0ExampleExpected()"), W == DFSave::WorldV0ExampleExpected());
	}
	else
	{
		AddError(TEXT("World v0: ") + Err);
	}
	// GetBlob upgrades a copy: the stored blob is still version 0.
	TestEqual(TEXT("stored blob untouched"), Save->Blobs.FindChecked(BlobKey(DFSave::KeyWorld)).Version, 0);

	// Through the UE container too (a v0 blob in a file read by this build).
	TArray<uint8> Bytes;
	UDragonSaveGame* Back = UGameplayStatics::SaveGameToMemory(Save, Bytes) ? Cast<UDragonSaveGame>(UGameplayStatics::LoadGameFromMemory(Bytes)) : nullptr;
	if (TestNotNull(TEXT("v0 save round-trips"), Back))
	{
		DFSave::WorldStateData W;
		TestTrue(TEXT("v0 from memory upgrades equal"), Back->GetBlob(BlobKey(DFSave::KeyWorld), J) && DFSave::WorldStateData::FromJson(J, W) && W == DFSave::WorldV0ExampleExpected());
	}

	// A save from a later build: never guessed at.
	FDragonSaveBlob V99;
	V99.Version = 99;
	V99.Json = TEXT("{}");
	Save->Blobs.Add(BlobKey(DFSave::KeyStory), V99);
	Err.Reset();
	TestFalse(TEXT("a version-99 blob is refused"), Save->GetBlob(BlobKey(DFSave::KeyStory), J, &Err));
	TestFalse(TEXT("the refusal says why"), Err.IsEmpty());

	// Missing and unreadable blobs are errors, not empty data.
	TestFalse(TEXT("a missing blob is refused"), Save->GetBlob(BlobKey(DFSave::KeyHunt), J, &Err));
	FDragonSaveBlob Bad;
	Bad.Version = 1;
	Bad.Json = TEXT("{\"clock\": ");
	Save->Blobs.Add(BlobKey(DFSave::KeyAtlas), Bad);
	TestFalse(TEXT("an unparsable blob is refused"), Save->GetBlob(BlobKey(DFSave::KeyAtlas), J, &Err));
	return true;
}

// --- DragonFlight.Save.Dump: the readable dump (DF.SaveDump, F8 save.json) carries every blob ----------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonSaveDumpTest, "DragonFlight.Save.Dump", DRAGON_SAVE_TEST_FLAGS)

bool FDragonSaveDumpTest::RunTest(const FString& Parameters)
{
	using namespace DragonSaveTest;
	UDragonSaveGame* Save = MakeFullSave();
	for (const bool bPretty : { true, false })
	{
		const TCHAR* What = bPretty ? TEXT("pretty dump") : TEXT("compact dump");
		const FString Text = Save->ToDumpJson(bPretty);
		TestTrue(*FString::Printf(TEXT("%s names its format"), What), Text.Contains(TEXT("dragonflight.save")));
		FString Err;
		UDragonSaveGame* Back = UDragonSaveGame::FromDumpJson(Text, GetTransientPackage(), &Err);
		if (!TestNotNull(*FString::Printf(TEXT("%s reads back (%s)"), What, *Err), Back)) continue;
		SameBlobValues(*this, *Save, *Back, What);
		SameHeader(*this, Save->Header, Back->Header, false, What);
		TestEqual(*FString::Printf(TEXT("%s leaves the thumbnail out"), What), Back->Header.ThumbnailJpeg.Num(), 0);
		// And the blobs still decode (FromDumpJson does not migrate; GetBlob does).
		DragonCore::Json J;
		DFSave::WorldStateData W;
		TestTrue(*FString::Printf(TEXT("%s: World decodes equal"), What), Back->GetBlob(BlobKey(DFSave::KeyWorld), J) && DFSave::WorldStateData::FromJson(J, W) && W == MakeWorld());
	}
	FString Err;
	TestNull(TEXT("garbage is not a dump"), UDragonSaveGame::FromDumpJson(TEXT("{\"format\": \"something else\"}"), GetTransientPackage(), &Err));
	return true;
}

// --- DragonFlight.Save.Disk: a real slot file, written, listed, read and deleted ---------------------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonSaveDiskTest, "DragonFlight.Save.Disk", DRAGON_SAVE_TEST_FLAGS)

bool FDragonSaveDiskTest::RunTest(const FString& Parameters)
{
	using namespace DragonSaveTest;
	UWorld* World = FindGameWorld();
	UDragonSaveSubsystem* SS = SaveSubsystem(World);
	if (!SS)
	{
		AddError(TEXT("needs the running game (-game) with UDragonGameInstance: no save subsystem found"));
		return false;
	}
	const int32 Saga = DFSave::TestSaga;
	const FString Slot = DragonBridge::ToF(DFSave::SlotName(Saga, DFSave::SlotKind::Manual, 0));
	SS->DeleteSaga(Saga);   // a test that died half-way last time must not decide this one

	UDragonSaveGame* Save = SS->BuildSave(World, Saga, EDragonSaveKind::Manual, 0, EDragonSaveReason::Test, TEXT("disk test"));
	if (TestNotNull(TEXT("BuildSave"), Save))
	{
		for (int32 i = 0; i < 200; ++i) Save->Header.ThumbnailJpeg.Add(static_cast<uint8>(255 - i));
		TestEqual(TEXT("BuildSave writes all five blobs"), Save->Blobs.Num(), 5);
		int32 Bytes = 0;
		TestTrue(TEXT("WriteSync"), SS->WriteSync(Save, Slot, &Bytes));
		TestTrue(TEXT("the file has bytes"), Bytes > 0);
		TestTrue(TEXT("the slot exists"), UGameplayStatics::DoesSaveGameExist(Slot, 0));

		UDragonSaveGame* Back = SS->LoadSlot(Slot);
		if (TestNotNull(TEXT("LoadSlot"), Back))
		{
			SameHeader(*this, Save->Header, Back->Header, true, TEXT("disk"));
			for (const TPair<FName, FDragonSaveBlob>& P : Save->Blobs)
			{
				const FDragonSaveBlob* O = Back->Blobs.Find(P.Key);
				TestTrue(*FString::Printf(TEXT("blob %s identical on disk"), *P.Key.ToString()), O && O->Version == P.Value.Version && O->Json.Equals(P.Value.Json, ESearchCase::CaseSensitive));
			}
		}
		const TArray<FDragonSaveHeader> List = SS->ListSaga(Saga);
		TestEqual(TEXT("ListSaga finds the one save"), List.Num(), 1);
		TestEqual(TEXT("FindLatestSlot names it"), SS->FindLatestSlot(Saga), Slot);
	}

	SS->DeleteSaga(Saga);
	TestFalse(TEXT("DeleteSaga removes the slot"), UGameplayStatics::DoesSaveGameExist(Slot, 0));
	TestEqual(TEXT("the saga is empty"), SS->ListSaga(Saga).Num(), 0);
	return true;
}

// --- DragonFlight.Save.InPlace: capture, move him and turn the clock, apply: back where he was ---------

IMPLEMENT_SIMPLE_AUTOMATION_TEST(FDragonSaveInPlaceTest, "DragonFlight.Save.InPlace", DRAGON_SAVE_TEST_FLAGS)

bool FDragonSaveInPlaceTest::RunTest(const FString& Parameters)
{
	using namespace DragonSaveTest;

	struct FState
	{
		int32 Step = 0;
		double StartedAt = 0.0;
		TStrongObjectPtr<UDragonSaveGame> Save;   // held across frames: GC runs between them
		FVector PosM = FVector::ZeroVector;
		double Hours = 0.0;
		bool bWasSaga = false;
	};
	TSharedRef<FState> St = MakeShared<FState>();
	St->StartedAt = FPlatformTime::Seconds();

	auto Step = [this, St]() -> bool
	{
		UWorld* World = FindGameWorld();
		UDragonSaveSubsystem* SS = SaveSubsystem(World);
		UDragonWorldStateSubsystem* WS = World && World->GetGameInstance() ? World->GetGameInstance()->GetSubsystem<UDragonWorldStateSubsystem>() : nullptr;
		ADragonPawn* Pawn = FindDragon(World);
		auto Finish = [&]() -> bool
		{
			// The play mode as it was (the save is applied as saga 0, so this is belt and braces).
			if (UDragonGameInstance* GI = World ? Cast<UDragonGameInstance>(World->GetGameInstance()) : nullptr)
			{
				if (!St->bWasSaga && GI->GetPlayMode() == EDragonPlayMode::Saga) GI->EndSaga();
			}
			if (SS) SS->DeleteSaga(DFSave::TestSaga);
			St->Save.Reset();
			return true;
		};

		if (St->Step == 0)
		{
			// Wait for the dragon (the test may start while the map is still coming up).
			if (!SS || !WS || !Pawn)
			{
				if (FPlatformTime::Seconds() - St->StartedAt > 30.0)
				{
					AddError(TEXT("no game world, save subsystem, world state or dragon after 30 s (run it in -game)"));
					return Finish();
				}
				return false;
			}
			if (UDragonGameInstance* GI = Cast<UDragonGameInstance>(World->GetGameInstance())) St->bWasSaga = GI->GetPlayMode() == EDragonPlayMode::Saga;
			UDragonSaveGame* Save = SS->BuildSave(World, DFSave::TestSaga, EDragonSaveKind::Manual, 0, EDragonSaveReason::Test, TEXT("in place"));
			if (!Save)
			{
				AddError(TEXT("BuildSave failed"));
				return Finish();
			}
			// Saga 0: applying it must not switch this run into Saga mode (autosaves, a quit save).
			Save->Header.Saga = 0;
			St->Save.Reset(Save);
			St->PosM = Pawn->GetPosM();
			St->Hours = WS->CaptureData(World).Hours;
			DragonCore::Json J;
			DFSave::WorldStateData W;
			if (!Save->GetBlob(FName(DFSave::KeyWorld), J) || !DFSave::WorldStateData::FromJson(J, W) || !W.bHasPose)
			{
				AddError(TEXT("the captured World blob has no pose"));
				return Finish();
			}
			// Move him 500 m and turn the clock 5 hours.
			Pawn->PhotoPose(St->PosM + FVector(500.0, 0.0, 0.0), static_cast<float>(W.Pose.YawDeg));
			WS->SetHour(static_cast<float>(FMath::Fmod(St->Hours + 5.0, 24.0)));
			St->Step = 1;
			return false;
		}

		if (!SS || !WS || !Pawn || !St->Save.IsValid())
		{
			AddError(TEXT("the world went away during the test"));
			return Finish();
		}
		// Next frame: he really moved, then the save puts him back.
		const double Moved = FVector::Dist(Pawn->GetPosM(), St->PosM);
		TestTrue(*FString::Printf(TEXT("the dragon moved before the load (%.1f m)"), Moved), Moved > 400.0);
		FString Err;
		if (!TestTrue(TEXT("ApplySave"), SS->ApplySave(St->Save.Get(), World, &Err)))
		{
			AddError(TEXT("ApplySave: ") + Err);
			return Finish();
		}
		const double Back = FVector::Dist(Pawn->GetPosM(), St->PosM);
		const double Hours = WS->CaptureData(World).Hours;
		TestTrue(*FString::Printf(TEXT("back within 0.5 m (%.3f m)"), Back), Back <= 0.5);
		TestTrue(*FString::Printf(TEXT("the hour is back within 0.01 h (%.4f vs %.4f)"), Hours, St->Hours), HourDelta(Hours, St->Hours) <= 0.01);
		return Finish();
	};
	ADD_LATENT_AUTOMATION_COMMAND(FFunctionLatentCommand(Step));
	return true;
}

#undef DRAGON_SAVE_TEST_FLAGS

#endif // WITH_DEV_AUTOMATION_TESTS
