#include "DragonHuntVerify.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntStructure.h"
#include "DragonPerson.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonBindModel.h"
#include "Core/DragonHuntDirector.h"
#include "Core/DragonHuntSafety.h"
#include "Core/DragonJson.h"
#include "Core/DragonPerception.h"
#include "Components/PrimitiveComponent.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "HAL/PlatformMisc.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"
#include <cmath>
#include <string>
#include <vector>

// -HuntSelfTest and -HuntAutoplay (IMPL_M2 §8.3, §8.4). Everything here is unattended: lines go to the
// log with a "[HuntTest]" / "[HuntAuto]" prefix that Tools/mini.sh greps, and the run quits itself.

namespace
{
	namespace HP = DragonCore::Hunt::Perception;
	namespace HB = DragonCore::Hunt::Bind;
	namespace HD = DragonCore::Hunt::Director;
	namespace HS = DragonCore::Hunt::Safety;

	bool HuntVerify_Flag(const TCHAR* Name)
	{
		return FParse::Param(FCommandLine::Get(), Name);
	}

	/** Data/Hunt/<File> in the dev tree (mini.sh sync copies it), else Content/WorldData/Hunt/<File> (a package). */
	FString HuntVerify_DataPath(const TCHAR* File)
	{
		const FString Dev = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / TEXT("Data/Hunt") / File);
		if (FPaths::FileExists(Dev)) return Dev;
		return FPaths::ConvertRelativePathToFull(FPaths::ProjectContentDir() / TEXT("WorldData/Hunt") / File);
	}

	/** The expected row's terms against the C++ result; empty when every term is within 1e-4. */
	FString HuntVerify_CaseDiff(const DragonCore::Json& E, const HP::CaseResult& R)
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

	/** One report line: logged (Display, or Error for a failure) and kept for the caller. */
	struct FHuntReport
	{
		FString& Out;
		int32 Fails = 0;
		explicit FHuntReport(FString& InOut) : Out(InOut) {}
		void Line(const FString& S, bool bOk = true)
		{
			if (bOk) { UE_LOG(LogDragon, Display, TEXT("[HuntTest] %s"), *S); }
			else { UE_LOG(LogDragon, Error, TEXT("[HuntTest] %s"), *S); }
			Out += TEXT("[HuntTest] ") + S + TEXT("\n");
			if (!bOk) ++Fails;
		}
	};

	const TCHAR* PassFail(bool b) { return b ? TEXT("PASS") : TEXT("FAIL"); }

	// --- the parts of the self test ----------------------------------------------------------------------

	void SelfTest_Perception(FHuntReport& Rep)
	{
		std::string CasesText, ExpectedText;
		const FString CasesPath = HuntVerify_DataPath(TEXT("perception_cases.json"));
		const FString ExpectedPath = HuntVerify_DataPath(TEXT("perception_expected.json"));
		if (!DragonBridge::ReadFileUtf8(CasesPath, CasesText) || !DragonBridge::ReadFileUtf8(ExpectedPath, ExpectedText))
		{
			Rep.Line(FString::Printf(TEXT("perception FAIL: %s or %s missing (run Tools/hunt_reference.py)"), *CasesPath, *ExpectedPath), false);
			return;
		}
		DragonCore::Json CasesJ, ExpectedJ;
		std::string Err;
		std::vector<HP::Case> Cases;
		if (!DragonCore::Json::Parse(CasesText, CasesJ, &Err) || !HP::ParseCases(CasesJ, Cases, &Err))
		{
			Rep.Line(FString::Printf(TEXT("perception FAIL: perception_cases.json: %s"), *DragonBridge::ToF(Err)), false);
			return;
		}
		if (!DragonCore::Json::Parse(ExpectedText, ExpectedJ, &Err) || !ExpectedJ.Get("cases").IsArray())
		{
			Rep.Line(FString::Printf(TEXT("perception FAIL: perception_expected.json: %s"), *DragonBridge::ToF(Err)), false);
			return;
		}
		const DragonCore::Json& Exp = ExpectedJ.Get("cases");
		int32 Good = 0;
		for (const HP::Case& C : Cases)
		{
			const DragonCore::Json* E = nullptr;
			for (size_t i = 0; i < Exp.Size(); ++i)
				if (Exp[i].Str("name") == C.Name) { E = &Exp[i]; break; }
			const HP::CaseResult R = HP::RunCase(C);
			const FString Row = DragonBridge::ToF(HP::FormatRow(R));
			const FString Diff = E ? HuntVerify_CaseDiff(*E, R) : FString(TEXT("no expected row"));
			// The per-case rows are information; the one summary line below carries the verdict.
			UE_LOG(LogDragon, Display, TEXT("[HuntTest] %s %s"), *Row, Diff.IsEmpty() ? TEXT("ok") : *(TEXT("DIFF ") + Diff));
			Rep.Out += FString::Printf(TEXT("[HuntTest] %s %s\n"), *Row, Diff.IsEmpty() ? TEXT("ok") : *(TEXT("DIFF ") + Diff));
			if (Diff.IsEmpty()) ++Good;
		}
		const bool bOk = Good == (int32)Cases.size() && Cases.size() == Exp.Size() && Cases.size() > 0;
		Rep.Line(FString::Printf(TEXT("perception %d/%d %s"), Good, (int32)Cases.size(), PassFail(bOk)), bOk);
	}

	void SelfTest_Golden(FHuntReport& Rep)
	{
		const FString Path = DragonFlightGolden::DefaultPath();
		const FString Text = DragonFlightGolden::Run();
		FString Fnv;
		{
			int32 At = INDEX_NONE;
			if (Text.FindLastChar(TEXT('='), At)) Fnv = Text.Mid(At + 1).TrimEnd();
		}
		if (HuntVerify_Flag(TEXT("FlightGoldenWrite")))
		{
			const bool bOk = DragonFlightGolden::Write(Path);
			Rep.Line(FString::Printf(TEXT("golden %s frames=%d fnv=%s (written to %s)"), bOk ? TEXT("WRITTEN") : TEXT("FAIL"), DragonFlightGolden::Frames, *Fnv, *Path), bOk);
			return;
		}
		FString Diff;
		const bool bOk = DragonFlightGolden::Compare(Path, Diff);
		if (bOk) Rep.Line(FString::Printf(TEXT("golden PASS frames=%d fnv=%s"), DragonFlightGolden::Frames, *Fnv));
		else Rep.Line(FString::Printf(TEXT("golden FAIL %s"), *Diff), false);
	}

	void SelfTest_Core(FHuntReport& Rep)
	{
		// Bind: four hand nets, two on each wing -> the gates the flight model and the pawn read (DragonBindModel.h).
		{
			HB::Model M;
			M.Add(DragonCore::Hunt::RestraintKind::HandNet, DragonCore::Hunt::Attach::WingL);
			M.Add(DragonCore::Hunt::RestraintKind::HandNet, DragonCore::Hunt::Attach::WingL);
			M.Add(DragonCore::Hunt::RestraintKind::HandNet, DragonCore::Hunt::Attach::WingR);
			M.Add(DragonCore::Hunt::RestraintKind::HandNet, DragonCore::Hunt::Attach::WingR);
			const double V = HB::Def(DragonCore::Hunt::RestraintKind::HandNet).BindValue;
			const double WantBind = FMath::Min(100.0, 4.0 * V);
			const double WantWing = FMath::Min(1.0, 2.0 * V / 40.0);
			const HB::FlightGates G = M.Gates();
			const double Bind = M.GetBind();
			const bool bOk = M.Count() == 4 && FMath::Abs(Bind - WantBind) < 1e-9
				&& FMath::Abs(G.WingL - WantWing) < 1e-9 && FMath::Abs(G.WingR - WantWing) < 1e-9
				&& G.bNoRoll == (Bind >= 35.0) && G.bNoBurst == (Bind >= 40.0) && G.bNoKnife == (WantWing > 0.3)
				&& G.bNoManoeuvre == (G.Lift() < 0.7) && FMath::Abs(G.Asym()) < 1e-9;
			Rep.Line(FString::Printf(TEXT("core Bind 4 nets -> bind=%.1f wingL=%.2f wingR=%.2f lift=%.2f noBurst=%d noRoll=%d noKnife=%d noManoeuvre=%d %s"),
				Bind, G.WingL, G.WingR, G.Lift(), G.bNoBurst ? 1 : 0, G.bNoRoll ? 1 : 0, G.bNoKnife ? 1 : 0, G.bNoManoeuvre ? 1 : 0, PassFail(bOk)), bOk);
		}
		// The fair-play scheduler: cap, stagger, no chain-lock, mercy, struggle, captive (each case alone).
		{
			const DragonCore::Hunt::Tuning T = DragonCore::Hunt::TuningFor(DragonCore::Hunt::Difficulty::Watchful);
			HD::ThrowScheduler S;
			S.SetTuning(T);
			S.Reset();
			using R = HD::Refusal;
			int32 Bad = 0;
			auto Expect = [&Bad](R Got, R Want) { if (Got != Want) ++Bad; };
			Expect(S.Check(10.0, T.MaxInFlight, 99.0, false, false), R::Cap);
			Expect(S.Check(10.0, 0, 99.0, false, false), R::None);
			S.NoteThrow(10.0);
			Expect(S.Check(10.0 + T.Stagger * 0.5, 0, 99.0, false, false), R::Stagger);
			Expect(S.Check(10.0 + T.Stagger + 0.01, 0, 0.5, false, false), R::FreshSnare);
			Expect(S.Check(10.0 + T.Stagger + 0.01, 0, 99.0, false, false), R::None);
			S.NoteShed(12.0);
			Expect(S.Check(12.0 + T.MercyS * 0.5, 0, 99.0, false, false), R::Mercy);
			Expect(S.Check(12.0 + T.MercyS + 0.01, 0, 99.0, false, false), R::None);
			Expect(S.Check(30.0, 0, 99.0, true, false), R::Struggle);
			Expect(S.Check(30.0, 0, 99.0, false, true), R::Captive);
			Rep.Line(FString::Printf(TEXT("core scheduler cap/stagger/freshsnare/mercy/struggle/captive %s (%d wrong)"), PassFail(Bad == 0), Bad), Bad == 0);
		}
		// S4 bounds (the knock window the brain draws from) and S2's constants as the bible says.
		{
			const bool bOk = HS::IsLegalKnock(45.0) && HS::IsLegalKnock(75.0) && !HS::IsLegalKnock(44.5) && !HS::IsLegalKnock(75.5)
				&& HS::MaxDropM == 2.2 && HS::MinBurstClearM == 3.0;
			Rep.Line(FString::Printf(TEXT("core safety knock 45-75 s, drop 2.2 m, burst clear 3 m %s"), PassFail(bOk)), bOk);
		}
	}

	void SelfTest_Camp(UWorld* World, FHuntReport& Rep)
	{
		UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
		if (!Hunt || UDragonHuntSubsystem::IsHuntDisabled())
		{
			Rep.Line(TEXT("camp FAIL: no hunt subsystem (or -NoHunt)"), false);
			return;
		}
		const FHuntWorldDef& Def = Hunt->GetWorldDef();
		if (Def.Camps.Num() == 0)
		{
			Rep.Line(TEXT("camp FAIL: Hunt.json not loaded (no camps)"), false);
			return;
		}
		const FHuntCampDef& Camp = Def.Camps[0];
		const FHuntRoadDef* Road = Def.FindRoad(Camp.Road);
		const TArray<FHuntPerson>& People = Hunt->GetPeople();
		int32 Structures = 0;
		for (const TWeakObjectPtr<ADragonHuntStructure>& S : Hunt->GetStructures()) if (S.IsValid()) ++Structures;
		const bool bLoaded = People.Num() > 0 && Structures > 0 && Road && Road->LengthM > 0.f && Road->FordIndex != INDEX_NONE;
		Rep.Line(FString::Printf(TEXT("Hunt.json loaded camp=%s people=%d structures=%d road=%.0f m ford=%.0f m %s"), *Camp.Id.ToString(), People.Num(), Structures,
			Road ? Road->LengthM : 0.f, Road ? Road->FordDistance() : 0.f, PassFail(bLoaded)), bLoaded);

		// S1 against the live camp: a synthetic bolt from 60 m out and 12 m up straight at each person's chest,
		// in 3 m sub-steps (the plasma's own trace steps are about this), must air-burst >= 3 m from everyone.
		int32 Fused = 0, Clear = 0, Skipped = 0;
		float Worst = 1e9f;
		const int32 EnsuresBefore = Hunt->GetEnsureCount();
		for (int32 i = 0; i < People.Num(); ++i)
		{
			const FHuntPerson& P = People[i];
			if (P.bInside) { ++Skipped; continue; }   // asleep in the lean-to: nothing to aim at
			FVector Out = (P.PosM - Camp.CentreM).GetSafeNormal2D();
			if (Out.IsNearlyZero()) Out = FVector(1.0, 0.0, 0.0);
			const FVector To = P.ChestM();
			const FVector From = To + Out * 60.0 + FVector(0.0, 0.0, 12.0);
			const int32 Steps = FMath::CeilToInt((float)(FVector::Dist(From, To) / 3.0));
			bool bBurst = false;
			for (int32 s = 0; s < Steps && !bBurst; ++s)
			{
				const FVector A = FMath::Lerp(From, To, (double)s / Steps);
				const FVector B = FMath::Lerp(From, To, (double)(s + 1) / Steps);
				FVector BurstCm;
				if (Hunt->SparkStep(A * DragonUnits::M, B * DragonUnits::M, BurstCm))
				{
					bBurst = true;
					const float Near = Hunt->NearestPersonM(BurstCm / DragonUnits::M);
					Worst = FMath::Min(Worst, Near);
					if (Near >= (float)HS::MinBurstClearM - 1e-3f) ++Clear;
					else UE_LOG(LogDragon, Error, TEXT("[HuntTest] mercy fuse: bolt at %s burst %.2f m from a person"), *P.Id.ToString(), Near);
				}
			}
			if (bBurst) ++Fused;
			else UE_LOG(LogDragon, Error, TEXT("[HuntTest] mercy fuse: bolt at %s never fused"), *P.Id.ToString());
		}
		const int32 Aimed = People.Num() - Skipped;
		const bool bFuseOk = Aimed > 0 && Fused == Aimed && Clear == Aimed;
		Rep.Line(FString::Printf(TEXT("mercy fuse live camp bolts=%d fused=%d clear=%d nearest=%.2f m (inside skipped %d) %s"), Aimed, Fused, Clear, Worst > 1e8f ? -1.f : Worst, Skipped, PassFail(bFuseOk)), bFuseOk);

		// S2 from where everyone stands and from every spot: 12 directions, 5 m each, safe or zero.
		const FHuntTerrain& T = Hunt->GetTerrain();
		int32 Shoves = 0, Safe = 0, Zero = 0;
		auto TryFrom = [&](const FVector& StartM)
		{
			const DragonCore::Vec3 Start = DragonBridge::ToVec3(FVector(StartM.X, StartM.Y, T.HeightAt(StartM.X, StartM.Y)));
			for (int32 k = 0; k < 12; ++k)
			{
				const HS::ShoveResult R = HS::SafeKnockback(T, T, Start, k * (DragonCore::Pi / 6.0), 5.0);
				++Shoves;
				if (R.DistM <= 0.0) { ++Zero; ++Safe; }
				else if (HS::IsSafeShove(T, T, Start, R.End)) ++Safe;
				else UE_LOG(LogDragon, Error, TEXT("[HuntTest] knockback unsafe from %s dir %d -> %s"), *StartM.ToString(), k, *DragonBridge::ToFVector(R.End).ToString());
			}
		};
		for (const FHuntPerson& P : People) TryFrom(P.PosM);
		for (const FHuntSpot& S : Camp.Spots) TryFrom(S.PosM);
		const bool bShoveOk = Shoves > 0 && Safe == Shoves;
		Rep.Line(FString::Printf(TEXT("knockback %d shoves safe=%d zero=%d %s"), Shoves, Safe, Zero, PassFail(bShoveOk)), bShoveOk);

		// No ragdolls: every person actor in the pool has no physics and no collision.
		int32 Actors = 0, Comps = 0, Bad = 0;
		for (TActorIterator<ADragonPerson> It(World); It; ++It)
		{
			++Actors;
			TArray<UPrimitiveComponent*> Prims;
			It->GetComponents<UPrimitiveComponent>(Prims);
			for (const UPrimitiveComponent* C : Prims)
			{
				++Comps;
				if (C->IsSimulatingPhysics() || C->GetCollisionEnabled() != ECollisionEnabled::NoCollision) ++Bad;
			}
		}
		Rep.Line(FString::Printf(TEXT("people physics off actors=%d components=%d bad=%d %s"), Actors, Comps, Bad, PassFail(Bad == 0)), Bad == 0);

		const int32 Ensures = Hunt->GetEnsureCount();
		Rep.Line(FString::Printf(TEXT("safety ensures=%d (during the self test %d) %s"), Ensures, Ensures - EnsuresBefore, PassFail(Ensures == 0)), Ensures == 0);
	}
}

// --- UDragonHuntVerify ---------------------------------------------------------------------------

bool UDragonHuntVerify::IsRequested()
{
	FString V;
	return HuntVerify_Flag(TEXT("HuntSelfTest")) || HuntVerify_Flag(TEXT("HuntAutoplay")) || FParse::Value(FCommandLine::Get(), TEXT("HuntAutoplay="), V);
}

void UDragonHuntVerify::Start(UWorld* InWorld)
{
	World = InWorld;
	Since = 0.f;
	bSelfTest = HuntVerify_Flag(TEXT("HuntSelfTest"));
	bSelfTestDone = false;
	int32 Quit = 1;
	FParse::Value(FCommandLine::Get(), TEXT("HuntAutoplayQuit="), Quit);
	bQuitWhenDone = Quit != 0;

	FString Mode;
	const bool bAuto = HuntVerify_Flag(TEXT("HuntAutoplay")) || FParse::Value(FCommandLine::Get(), TEXT("HuntAutoplay="), Mode);
	if (bAuto && InWorld)
	{
		const FDragonHuntAutopilot::EVariant Variant = FDragonHuntAutopilot::ParseVariant(Mode);
		Autopilot = MakeUnique<FDragonHuntAutopilot>();
		Autopilot->Start(InWorld, Variant);
	}
	UE_LOG(LogDragon, Display, TEXT("[HuntTest] verify start selftest=%d autoplay=%s quit=%d"), bSelfTest ? 1 : 0,
		Autopilot ? (Mode.IsEmpty() ? TEXT("capture") : *Mode) : TEXT("off"), bQuitWhenDone ? 1 : 0);
}

TStatId UDragonHuntVerify::GetStatId() const
{
	RETURN_QUICK_DECLARE_CYCLE_STAT(UDragonHuntVerify, STATGROUP_Tickables);
}

void UDragonHuntVerify::Tick(float DeltaTime)
{
	UWorld* W = World.Get();
	if (!W) return;
	Since += DeltaTime;

	if (bSelfTest && !bSelfTestDone)
	{
		// 3 s of world time, and the heightmap the camp and the knock-back tests stand on (20 s at most).
		const UGameInstance* GI = W->GetGameInstance();
		const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
		if (Since >= 3.f && ((WS && WS->IsLoaded()) || Since >= 20.f))
		{
			bSelfTestDone = true;
			FString Report;
			RunSelfTest(W, Report);
			if (!Autopilot && bQuitWhenDone)
			{
				World.Reset();   // nothing more to tick while the engine shuts down
				FPlatformMisc::RequestExit(false, TEXT("HuntSelfTest done"));
				return;
			}
		}
	}

	if (Autopilot)
	{
		if (!Autopilot->IsDone()) Autopilot->Tick(W, DeltaTime);
		if (Autopilot->IsDone())
		{
			UE_LOG(LogDragon, Display, TEXT("[HuntAuto] done %s%s"), Autopilot->Passed() ? TEXT("PASS") : TEXT("FAIL "), *Autopilot->GetFailure());
			Autopilot.Reset();
			if (bQuitWhenDone && (!bSelfTest || bSelfTestDone))
			{
				World.Reset();
				FPlatformMisc::RequestExit(false, TEXT("HuntAutoplay done"));
			}
		}
	}
}

bool UDragonHuntVerify::RunSelfTest(UWorld* InWorld, FString& OutReport)
{
	OutReport.Reset();
	FHuntReport Rep(OutReport);
	Rep.Line(FString::Printf(TEXT("self test begin (world t=%.1f s)"), InWorld ? InWorld->GetTimeSeconds() : 0.f));
	SelfTest_Perception(Rep);
	SelfTest_Golden(Rep);
	SelfTest_Core(Rep);
	if (InWorld) SelfTest_Camp(InWorld, Rep);
	else Rep.Line(TEXT("camp FAIL: no world"), false);
	if (Rep.Fails == 0) Rep.Line(TEXT("ALL PASS"));
	else
	{
		const int32 N = Rep.Fails;
		Rep.Line(FString::Printf(TEXT("FAIL %d"), N), false);
		Rep.Fails = N;
	}
	return Rep.Fails == 0;
}
