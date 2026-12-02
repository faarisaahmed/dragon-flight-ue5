#include "DragonHuntVerify.h"
#include "DragonFlight.h"
#include "DragonHuntSubsystem.h"
#include "DragonPawn.h"
#include "DragonPersonSkeletal.h"
#include "RHI.h"
#include "DragonRestraintComponent.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"

// The Bench "hunt_camp" leg (ROADMAP M2: hunt GT <= 1.8 ms; IMPL_M2 §8.6, integrator edit J). The bench
// hovers him 40 m over the camp at 13:00; BeginLeg rouses the lag and adds 32 bench-crowd records so the
// budget is measured with a crowd in every tier; SampleFrame reads the hunt's own per-frame cost from its
// telemetry (FHuntTelemetry::GameThreadMs, measured round tick phases 1-9); EndLeg writes the Bench.txt
// line. Runs in Shipping too (the bench does): nothing here is dev-only.

namespace
{
	constexpr int32 BenchCrowd = 32;
	constexpr float BenchAglM = 40.f;
	constexpr float BenchHours = 13.f;
	constexpr double BenchBudgetMs = 1.80;
	constexpr double BenchDriftM = 3.0;

	struct FBenchState
	{
		bool bActive = false;
		TArray<float> GtMs;               // reserved once: no allocation per frame for a normal leg length
		TArray<float> PeopleMs;           // IMPL_People2: the skeletal people's game-thread ms per frame
		TArray<float> GpuMs;              // the GPU frame (measured, not a gate)
		FVector HoverM = FVector::ZeroVector;
		float HoverYawDeg = 0.f;
		int32 Refused = 0;                // nets that reached him and were taken straight off again
		int32 Repins = 0;
	};
	FBenchState GBench;

	ADragonPawn* Bench_Pawn(UWorld* W)
	{
		APlayerController* PC = W ? W->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}
}

bool DragonHuntBench::GetLeg(UWorld* World, FVector& OutPosM, float& OutYawDeg, float& OutAglM, float& OutHours)
{
	const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	if (!Hunt || UDragonHuntSubsystem::IsHuntDisabled() || Hunt->GetWorldDef().Camps.Num() == 0) return false;
	// The bench stands him on the heightmap + AglM at (X, Y); Z here is only for the log.
	OutPosM = Hunt->GetWorldDef().Camps[0].CentreM;
	OutYawDeg = 0.f;
	OutAglM = BenchAglM;
	OutHours = BenchHours;
	return true;
}

void DragonHuntBench::BeginLeg(UWorld* World)
{
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	GBench.bActive = false;
	GBench.GtMs.Reset(4096);
	GBench.PeopleMs.Reset(4096);
	GBench.GpuMs.Reset(4096);
	FDragonSkeletalBody::ConsumeFrameMs();   // discard what accumulated before the leg
	GBench.Refused = GBench.Repins = 0;
	if (!Hunt || Hunt->GetWorldDef().Camps.Num() == 0) return;
	ADragonPawn* Pawn = Bench_Pawn(World);
	Hunt->SetFrozen(false);
	Hunt->ResetCamp();
	if (Pawn)
	{
		GBench.HoverM = Pawn->GetPosM();   // the bench has just posed him (edit J: after P->SetScript)
		GBench.HoverYawDeg = Pawn->GetActorRotation().Yaw;
		if (UDragonRestraintComponent* Rc = Pawn->GetRestraint()) { Rc->ClearAll(); Rc->DebugSetCondition(0.f, 0.f); }
	}
	Hunt->SpawnBenchCrowd(BenchCrowd);
	Hunt->ForceAlert(Hunt->GetWorldDef().Camps[0].Id);
	GBench.bActive = true;
	UE_LOG(LogDragon, Display, TEXT("[HuntBench] hunt_camp begin people=%d at %s"), Hunt->GetPeople().Num(), *GBench.HoverM.ToString());
}

void DragonHuntBench::SampleFrame(UWorld* World)
{
	if (!GBench.bActive) return;
	UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	if (!Hunt) return;
	GBench.GtMs.Add((float)Hunt->GetTelemetry().GameThreadMs);
	GBench.PeopleMs.Add((float)FDragonSkeletalBody::ConsumeFrameMs());
	GBench.GpuMs.Add((float)FPlatformTime::ToMilliseconds(RHIGetGPUFrameCycles()));

	// The leg measures the hunt with nets flying at a dragon who keeps hovering. The restraint component has
	// no "refuse hits" switch, so a net that lands is taken off at once, and if its snare has started to
	// drag him down he is put back where the leg posed him (the scheduler keeps throwing either way).
	ADragonPawn* Pawn = Bench_Pawn(World);
	if (!Pawn) return;
	if (UDragonRestraintComponent* Rc = Pawn->GetRestraint())
		if (Rc->GetBind() > 0.f || Rc->IsStruggling())
		{
			Rc->ClearAll();
			++GBench.Refused;
		}
	if (FVector::Dist(Pawn->GetPosM(), GBench.HoverM) > BenchDriftM)
	{
		Pawn->PhotoPose(GBench.HoverM, GBench.HoverYawDeg);
		Pawn->PhotoSpeed(0.f);
		++GBench.Repins;
	}
}

FString DragonHuntBench::EndLeg(UWorld* World)
{
	FString Line;
	if (!GBench.bActive || GBench.GtMs.Num() == 0)
	{
		Line = FString::Printf(TEXT("%-22s huntGT no samples (camp missing or -NoHunt) budget=%.2f FAIL\n"), TEXT("hunt_camp"), BenchBudgetMs);
	}
	else
	{
		TArray<float>& S = GBench.GtMs;
		double Sum = 0.0;
		for (const float V : S) Sum += V;
		const double Avg = Sum / S.Num();
		S.Sort();
		const float P99 = S[FMath::Clamp((int32)(S.Num() * 0.99f), 0, S.Num() - 1)];
		const float Max = S.Last();
		const int32 People = UDragonHuntSubsystem::Get(World) ? UDragonHuntSubsystem::Get(World)->GetPeople().Num() : 0;
		// The acceptance is the average (IMPL_M2 §8.6); p99 and max are there to see spikes.
		Line = FString::Printf(TEXT("%-22s huntGT avg=%.3f p99=%.3f max=%.3f budget=%.2f %s   frames=%d people=%d nets-refused=%d repins=%d\n"),
			TEXT("hunt_camp"), Avg, P99, Max, BenchBudgetMs, Avg <= BenchBudgetMs ? TEXT("PASS") : TEXT("FAIL"), S.Num(), People, GBench.Refused, GBench.Repins);
		double PSum = 0.0; for (const float V : GBench.PeopleMs) PSum += V;
		const double PAvg = GBench.PeopleMs.Num() ? PSum / GBench.PeopleMs.Num() : 0.0;
		Line += FString::Printf(TEXT("%-22s peopleGT avg=%.3f budget=1.00 %s\n"), TEXT("hunt_camp"), PAvg, PAvg <= 1.0 ? TEXT("PASS") : TEXT("FAIL"));
		double GSum = 0.0; for (const float V : GBench.GpuMs) GSum += V;
		Line += FString::Printf(TEXT("%-22s gpu avg=%.2f ms\n"), TEXT("hunt_camp"), GBench.GpuMs.Num() ? GSum / GBench.GpuMs.Num() : 0.0);
	}
	UE_LOG(LogDragon, Display, TEXT("[HuntBench] %s"), *Line.TrimEnd());

	// Leave the camp as the next leg expects it: the crowd gone, everyone calm, him clean.
	if (UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World)) Hunt->ResetCamp();
	if (ADragonPawn* Pawn = Bench_Pawn(World))
		if (UDragonRestraintComponent* Rc = Pawn->GetRestraint()) Rc->ClearAll();
	GBench.bActive = false;
	GBench.GtMs.Reset();
	GBench.PeopleMs.Reset();
	GBench.GpuMs.Reset();
	return Line;
}
