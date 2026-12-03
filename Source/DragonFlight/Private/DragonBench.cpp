// -Bench: a fixed flight through the world that measures the frame rate where it matters.
// Each leg: put the dragon somewhere, let streaming settle, then time 15 s of flight.
// Writes Saved/Bench.txt (Shipping has no log): avg fps, 1% low, worst, and the game / render
// / GPU thread times, so a drop can be pinned on the CPU or the GPU and on a place.

#include "DragonSettlementDirector.h"
#include "DragonGameMode.h"
#include "DragonPawn.h"
#include "DragonSky.h"
#include "DragonWorldSubsystem.h"
#include "DragonFlight.h"
#include "DragonHuntVerify.h"
#include "DragonHuntSubsystem.h"
#include "Engine/World.h"
#include "Engine/GameInstance.h"
#include "Engine/Engine.h"
#include "GameFramework/GameUserSettings.h"
#include "HAL/PlatformTime.h"
#include "Misc/CommandLine.h"
#include "Misc/FileHelper.h"
#include "DragonActTwo.h"
#include "DragonFlock.h"
#include "Misc/Paths.h"
#include "HAL/FileManager.h"
#include "RenderCore.h"
#include "RHI.h"
#include "UnrealClient.h"
#include "Components/VolumetricCloudComponent.h"
#include "RenderTimer.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/GameViewportClient.h"
#include "HAL/IConsoleManager.h"

namespace
{
	struct FLeg { FString Name; FVector PosM; float Yaw; float AglM; float Hours; int32 Weather; bool bGround; float Speed; };
	TArray<FLeg> Legs;
	int32 LegIdx = -1;
	double LegT = 0.0;
	TArray<float> FrameMs;
	TArray<double> VillageMs;   // M5: the vardvik_village leg's settlement-director ticks
	TArray<double> KettleMs;    // M6b: the kettle_night leg's hunt game-thread ms (Ketill's crew, braziers, fog, smoke, the falcon)
	TArray<double> CliffFlockMs, CliffActMs;   // M8a: the cliff_storm leg's flocks and Act II game-thread ms (800 kittiwakes, the fowlers, the storm)
	int32 CliffKitti = 0;
	double GameMs = 0, RenderMs = 0, GpuMs = 0; int32 Samples = 0;
	float WorstMs = 0, WorstGame = 0, WorstRender = 0, WorstGpu = 0;
	FString Spikes; int32 NSpikes = 0; float PrevDt = 0; double PrevT = 0;
	FString Out;
	double SETTLE = 5.0, MEASURE = 15.0;
}

bool ADragonPlayerController::IsBenchmarking()
{
	static const bool b = FParse::Param(FCommandLine::Get(), TEXT("Bench"));
	return b;
}

void ADragonPlayerController::TickBench(float Dt)
{
	ADragonPawn* P = Cast<ADragonPawn>(GetPawn());
	UDragonWorldSubsystem* W = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	ADragonSky* Sky = ADragonSky::Get(this);
	if (!P || !W || !W->IsLoaded() || !Sky) return;

	if (LegIdx < 0)
	{
		static double Boot = 0.0; Boot += Dt;
		if (Boot < 10.0) return;
		// -BenchCVars=r.A=1,r.B=2 : settings to try (works in Shipping, where -ini: and the console don't).
		FString CV;
		if (FParse::Value(FCommandLine::Get(), TEXT("BenchCVars="), CV, false))
		{
			TArray<FString> Pairs; CV.ParseIntoArray(Pairs, TEXT(","));
			for (const FString& Pr : Pairs)
			{
				FString K, V;
				if (Pr.Split(TEXT("="), &K, &V))
					if (IConsoleVariable* C = IConsoleManager::Get().FindConsoleVariable(*K)) { C->Set(*V, ECVF_SetByConsole); UE_LOG(LogDragon, Display, TEXT("Bench cvar %s=%s"), *K, *V); }
			}
		}
		FParse::Value(FCommandLine::Get(), TEXT("BenchSettle="), SETTLE);
		FParse::Value(FCommandLine::Get(), TEXT("BenchMeasure="), MEASURE);
		// Build the route: open sea, the home island low and on foot, the biggest islands, dusk, rain.
		const FVector H = W->GetHome() / 100.0;
		const FVector Sp = W->GetSpawn() / 100.0;
		Legs.Add({ TEXT("sea_high"), FVector(Sp.X, Sp.Y, 0), 0.f, 150.f, 13.f, 1, false, 40.f });
		Legs.Add({ TEXT("home_low"), FVector(H.X - 800.0, H.Y, 0), 0.f, 45.f, 13.f, 1, false, 35.f });
		Legs.Add({ TEXT("home_ground"), FVector(H.X, H.Y + 300.0, 0), 90.f, 0.f, 13.f, 1, true, 0.f });
		TArray<FDragonIsland> Is = W->GetIslands();
		Is.Sort([](const FDragonIsland& A, const FDragonIsland& B) { return A.Radius > B.Radius; });
		for (int32 i = 0; i < FMath::Min(6, Is.Num()); ++i)
		{
			const FVector C = Is[i].Centre / 100.0;
			const double R = Is[i].Radius / 100.0;
			// Named by island id ("isle_vardey"); before M3 the bake name ("isle_Hearthholm"): FDragonIds::ToWorldIsland
			// maps one to the other when comparing with an M2 baseline.
			const FString Leg = !Is[i].Id.IsNone() ? Is[i].Id.ToString() : FString::Printf(TEXT("isle_%s"), *Is[i].Name.Replace(TEXT(" "), TEXT("")));
			Legs.Add({ Leg, FVector(C.X - R * 0.9, C.Y, 0), 0.f, 70.f, 13.f, 1, false, 40.f });
		}
		Legs.Add({ TEXT("home_dusk"), FVector(H.X - 800.0, H.Y, 0), 0.f, 60.f, 19.6f, 1, false, 35.f });
		Legs.Add({ TEXT("home_rain"), FVector(H.X - 800.0, H.Y, 0), 0.f, 60.f, 14.f, 3, false, 35.f });
		// M2: hover over the hunt camp with the lag and a bench crowd all roused (hunt GT <= 1.8 ms).
		{ FVector HP; float HY = 0.f, HA = 0.f, HH = 13.f; if (DragonHuntBench::GetLeg(GetWorld(), HP, HY, HA, HH)) Legs.Add({ TEXT("hunt_camp"), HP, HY, HA, HH, 1, false, 0.f }); }
		// M5: hovering 25 m over Naust-torg at 13:00 with 16 of Varðvík's people out round the square (skeletal bodies,
		// the villager pool's actors): villageGT is the settlement director's tick (IMPL_M5 §7). Compare with -NoVillagers.
		Legs.Add({ TEXT("vardvik_village"), FVector(84.0, -2330.0, 0), 200.f, 25.f, 13.f, 1, false, 0.f });
		// M6b: Ketill at night (Ch IV's set): hovering 45 m over the pit floor south of the works, facing north up the pit to the
		// road's coil of braziers, in the overcast at 23:24, the pit's fog thick, the tar smoke, camp_ketill's watch with torches,
		// Bersi, the tribute falcons, and Fǫnn waiting on overhead (IMPL_M6 §20). Its own budget, apart from hunt_camp's.
		Legs.Add({ TEXT("kettle_night"), FVector(13075.0, 17180.0, 0), -100.f, 45.f, 23.4f, 2, false, 0.f });
		// M8a: Fuglabjarg in the storm (Ch VI's set piece): hovering 30 m over the swell 100 m off the sheer east face under the
		// second colony, facing the wall, at 15:00 in a storm, both of Fuglabjarg's colonies (800 kittiwakes) startled into the
		// air, the fowlers on their ropes, lightning reveals every 7-12 s (IMPL_M8 §7). Budget in IMPL_M8 §7.
		Legs.Add({ TEXT("cliff_storm"), FVector(-4700.0, -17860.0, 0), 180.f, 30.f, 15.f, 4, false, 0.f });
		FString Only;
		if (FParse::Value(FCommandLine::Get(), TEXT("BenchOnly="), Only))
		{
			TArray<FString> Keep; Only.ParseIntoArray(Keep, TEXT("+"));
			Legs.RemoveAll([&](const FLeg& Lg) { for (const FString& K : Keep) if (Lg.Name.StartsWith(K)) return false; return true; });
		}
		UGameUserSettings* S = GEngine->GetGameUserSettings();
		FVector2D VSize(0, 0); if (GEngine->GameViewport) GEngine->GameViewport->GetViewportSize(VSize);
		const IConsoleVariable* CSP = IConsoleManager::Get().FindConsoleVariable(TEXT("r.ScreenPercentage"));
		const IConsoleVariable* CSS = IConsoleManager::Get().FindConsoleVariable(TEXT("r.SecondaryScreenPercentage.GameViewport"));
		Out = CV.IsEmpty() ? FString() : FString::Printf(TEXT("cvars %s\n"), *CV);
		Out += FString::Printf(TEXT("viewport %.0fx%.0f  screen%% %.0f  secondary%% %.0f\n"), VSize.X, VSize.Y, CSP ? CSP->GetFloat() : -1.f, CSS ? CSS->GetFloat() : -1.f);
		Out += FString::Printf(TEXT("Bench %s  preset %d  res %dx%d  %s\n%-22s %7s %7s %7s %7s %7s %7s\n"),
			*FDateTime::Now().ToString(), S ? S->GetOverallScalabilityLevel() : -1,
			S ? S->GetScreenResolution().X : 0, S ? S->GetScreenResolution().Y : 0, *GetRenderResLabel(),
			TEXT("leg"), TEXT("avg"), TEXT("1%low"), TEXT("worst"), TEXT("game"), TEXT("render"), TEXT("gpu"));
		LegIdx = 0; LegT = -1.0;
	}

	if (LegIdx >= Legs.Num()) return;
	const FLeg& L = Legs[LegIdx];
	if (LegT < 0.0)
	{
		Sky->bAutoWeather = false;
		Sky->SetWeather((EDragonWeather)L.Weather, true);
		Sky->Hours = L.Hours;
		const double G = FMath::Max(0.0, W->HeightAt(L.PosM.X * 100.0, L.PosM.Y * 100.0) / 100.0);
		if (L.bGround) P->PhotoGround(FVector(L.PosM.X, L.PosM.Y, G), L.Yaw);
		else
		{
			float Yaw = L.Yaw; FParse::Value(FCommandLine::Get(), TEXT("BenchYaw="), Yaw);
			P->PhotoPose(FVector(L.PosM.X, L.PosM.Y, G + L.AglM), Yaw); P->PhotoSpeed(L.Speed);
		}
		if (ADragonSky* Sk = ADragonSky::Get(this))
		{
			float CH = -1.f; FParse::Value(FCommandLine::Get(), TEXT("BenchCloudHeight="), CH);
			float CS = -1.f; FParse::Value(FCommandLine::Get(), TEXT("BenchCloudStart="), CS);
			if (UVolumetricCloudComponent* VC = Sk->FindComponentByClass<UVolumetricCloudComponent>())
			{
				if (CH > 0.f) VC->SetLayerHeight(CH);
				if (CS > 0.f) VC->SetTracingStartMaxDistance(CS);
				float CM = -1.f; FParse::Value(FCommandLine::Get(), TEXT("BenchCloudMax="), CM);
				if (CM > 0.f) VC->SetTracingMaxDistance(CM);
			}
		}
		static float Turn = 0.12f; FParse::Value(FCommandLine::Get(), TEXT("BenchTurn="), Turn);
		ADragonPawn::FDragonScript Sc; Sc.bOn = true; Sc.WalkFwd = L.bGround ? 1.f : 0.f; Sc.Turn = L.bGround ? 0.f : Turn; Sc.Move = L.bGround ? 0.f : 1.f;   // fly, don't hover
		P->SetScript(Sc);
		if (L.Name == TEXT("hunt_camp")) { Sc.Move = 0.f; Sc.Turn = 0.f; P->SetScript(Sc); DragonHuntBench::BeginLeg(GetWorld()); }
		if (L.Name == TEXT("kettle_night"))
		{
			Sc.Move = 0.f; Sc.Turn = 0.f; P->SetScript(Sc);
			if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(GetWorld()))
			{
				Hunt->SetFrozen(false);
				Hunt->DebugM6b(TEXT("ketill:night"));
				FVector Rim;
				if (Hunt->GetM6bPoint(FName(TEXT("ragnfridr")), Rim)) Hunt->LaunchFalcon(FName(TEXT("fonn")), Rim + FVector(0.0, 0.0, 1.5), true);
			}
			KettleMs.Reset();
		}
		if (L.Name == TEXT("cliff_storm"))
		{
			Sc.Move = 0.f; Sc.Turn = 0.f; P->SetScript(Sc);
			if (UDragonActTwoSubsystem* A2 = UDragonActTwoSubsystem::Get(GetWorld()))
			{
				A2->StoryCommand(TEXT("fowlers:on"));
				A2->StoryCommand(TEXT("storm:on"));
			}
			if (ADragonFlocks* F = ADragonFlocks::Get(GetWorld()))
				for (int32 i = 0; i < F->NumColonies(); ++i)
					if (F->GetColony(i).Isle == FName(TEXT("isle_fuglabjarg"))) F->StartleColony(i, L.PosM);
			CliffFlockMs.Reset(); CliffActMs.Reset(); CliffKitti = 0;
		}
		if (L.Name == TEXT("vardvik_village"))
		{
			Sc.Move = 0.f; Sc.Turn = 0.f; P->SetScript(Sc);
			if (UDragonSettlementDirector* Vil = UDragonSettlementDirector::Get(GetWorld())) Vil->StageVillagers(FVector(84.0, -2330.0, 0.0), 45.f, 16, false);
			VillageMs.Reset();
		}
		LegT = 0.0; FrameMs.Reset(); GameMs = RenderMs = GpuMs = 0; Samples = 0; WorstMs = WorstGame = WorstRender = WorstGpu = 0; Spikes.Reset(); NSpikes = 0; PrevDt = 0;
		return;
	}
	const double Prev = LegT;
	LegT += Dt;
#if !UE_BUILD_SHIPPING
	// -BenchProfile: one GPU profile per leg, into the log.
	if (Prev < SETTLE + 7.0 && LegT >= SETTLE + 7.0 && FParse::Param(FCommandLine::Get(), TEXT("BenchProfile")))
	{
		UE_LOG(LogDragon, Display, TEXT("Bench profile: %s"), *L.Name);
		ConsoleCommand(TEXT("ProfileGPU"));
	}
#endif
	if (Prev < SETTLE + 6.0 && LegT >= SETTLE + 6.0 && FParse::Param(FCommandLine::Get(), TEXT("BenchShot")))
		FScreenshotRequest::RequestScreenshot(FPaths::ProjectSavedDir() / FString::Printf(TEXT("BenchShot_%s.png"), *L.Name), false, false);
	if (LegT < SETTLE) return;
	FrameMs.Add(Dt * 1000.f);
	const float Gm = FPlatformTime::ToMilliseconds(GGameThreadTime), Rm = FPlatformTime::ToMilliseconds(GRenderThreadTime);
	const float Gp = FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles());
	GameMs += Gm; RenderMs += Rm; GpuMs += FMath::Min(Gp, 200.f);
	if (Dt * 1000.f > WorstMs) { WorstMs = Dt * 1000.f; WorstGame = Gm; WorstRender = Rm; WorstGpu = Gp; }
	// A spike: the frame after it carries its thread times (they are reported a frame late).
	if (PrevDt * 1000.f > 40.f && NSpikes < 40)
	{
		++NSpikes;
		Spikes += FString::Printf(TEXT("    spike t=%.1fs %.0f ms: game %.1f (wait %.1f) render %.1f (wait %.1f) rhi %.1f gpu %.1f yaw %.0f\n"), PrevT, PrevDt * 1000.f,
			Gm, FPlatformTime::ToMilliseconds(GGameThreadWaitTime), Rm, FPlatformTime::ToMilliseconds(GRenderThreadWaitTime),
			FPlatformTime::ToMilliseconds(GRHIThreadTime), Gp, PlayerCameraManager ? PlayerCameraManager->GetCameraRotation().Yaw : 0.f);
	}
	PrevDt = Dt; PrevT = LegT;
	++Samples;
	if (L.Name == TEXT("hunt_camp")) DragonHuntBench::SampleFrame(GetWorld());
	if (L.Name == TEXT("vardvik_village"))
		if (const UDragonSettlementDirector* Vil = UDragonSettlementDirector::Get(GetWorld())) VillageMs.Add(Vil->GetLastTickMs());
	if (L.Name == TEXT("kettle_night"))
		if (const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(GetWorld())) KettleMs.Add(Hunt->GetTelemetry().GameThreadMs);
	if (L.Name == TEXT("cliff_storm"))
	{
		if (const ADragonFlocks* F = ADragonFlocks::Get(GetWorld())) { CliffFlockMs.Add(F->GetLastTickMs()); int32 G = 0, K = 0, H = 0; F->GetDrawn(G, K, H); CliffKitti = FMath::Max(CliffKitti, K); }
		if (const UDragonActTwoSubsystem* A2 = UDragonActTwoSubsystem::Get(GetWorld())) CliffActMs.Add(A2->GetLastTickMs());
	}
	if (LegT < SETTLE + MEASURE) return;

	TArray<float> Sorted = FrameMs; Sorted.Sort();
	double Sum = 0; for (float f : FrameMs) Sum += f;
	const float Avg = Sum / FMath::Max(1, FrameMs.Num());
	const float Low = Sorted[FMath::Clamp(int32(Sorted.Num() * 0.99f), 0, Sorted.Num() - 1)];
	Out += FString::Printf(TEXT("%-22s %7.1f %7.1f %7.1f %7.1f %7.1f %7.1f   worst: game %.1f render %.1f gpu %.1f\n"), *L.Name, 1000.0 / Avg, 1000.0 / Low, Sorted.Last(),
		GameMs / Samples, RenderMs / Samples, GpuMs / Samples, WorstGame, WorstRender, WorstGpu);
	Out += Spikes;
	UE_LOG(LogDragon, Display, TEXT("Bench %s: %.1f fps, 1%% low %.1f"), *L.Name, 1000.0 / Avg, 1000.0 / Low);
	if (L.Name == TEXT("hunt_camp")) Out += DragonHuntBench::EndLeg(GetWorld());
	if (L.Name == TEXT("vardvik_village"))
	{
		double VSum = 0.0, VMax = 0.0;
		for (double V : VillageMs) { VSum += V; VMax = FMath::Max(VMax, V); }
		const UDragonSettlementDirector* Vil = UDragonSettlementDirector::Get(GetWorld());
		Out += FString::Printf(TEXT("%-22s villageGT avg=%.3f max=%.3f drawn=%d out=%d\n"), TEXT("vardvik_village"), VillageMs.Num() ? VSum / VillageMs.Num() : 0.0, VMax,
			Vil ? Vil->NumDrawn() : 0, Vil ? Vil->NumOutside() : 0);
	}
	if (L.Name == TEXT("kettle_night"))
	{
		double KSum = 0.0, KMax = 0.0;
		for (double V : KettleMs) { KSum += V; KMax = FMath::Max(KMax, V); }
		const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(GetWorld());
		Out += FString::Printf(TEXT("%-22s huntGT avg=%.3f max=%.3f people=%d snuffed=%d\n"), TEXT("kettle_night"), KettleMs.Num() ? KSum / KettleMs.Num() : 0.0, KMax,
			Hunt ? Hunt->GetPeople().Num() : 0, Hunt ? Hunt->GetKetillSnuffed() : 0);
		if (UDragonHuntSubsystem* H2 = UDragonHuntSubsystem::Get(GetWorld())) H2->DebugM6b(TEXT("ketill:day"));
	}
	if (L.Name == TEXT("cliff_storm"))
	{
		double FSum = 0.0, FMax = 0.0, ASum = 0.0, AMax = 0.0;
		for (double V : CliffFlockMs) { FSum += V; FMax = FMath::Max(FMax, V); }
		for (double V : CliffActMs) { ASum += V; AMax = FMath::Max(AMax, V); }
		int32 Birds = 0;
		if (const ADragonFlocks* F = ADragonFlocks::Get(GetWorld()))
			for (int32 i = 0; i < F->NumColonies(); ++i)
				if (F->GetColony(i).Isle == FName(TEXT("isle_fuglabjarg"))) Birds += (int32)F->GetColony(i).Sim.Agents().size();
		Out += FString::Printf(TEXT("%-22s flocksGT avg=%.3f max=%.3f act2GT avg=%.3f max=%.3f fuglabjarg birds=%d kittiwakes drawn max=%d\n"), TEXT("cliff_storm"),
			CliffFlockMs.Num() ? FSum / CliffFlockMs.Num() : 0.0, FMax, CliffActMs.Num() ? ASum / CliffActMs.Num() : 0.0, AMax, Birds, CliffKitti);
		if (UDragonActTwoSubsystem* A2 = UDragonActTwoSubsystem::Get(GetWorld())) A2->StoryCommand(TEXT("act2:off"));
	}
	++LegIdx; LegT = -1.0;
	if (LegIdx >= Legs.Num())
	{
		FFileHelper::SaveStringToFile(Out, *(FPaths::ProjectSavedDir() / TEXT("Bench.txt")));
		FFileHelper::SaveStringToFile(Out, *(FPaths::ProjectSavedDir() / FString::Printf(TEXT("Bench_%s.txt"), *FDateTime::Now().ToString())));
		UE_LOG(LogDragon, Display, TEXT("%s"), *Out);
		if (FParse::Param(FCommandLine::Get(), TEXT("BenchQuit"))) FPlatformMisc::RequestExit(false, TEXT("Bench done"));
	}
}
