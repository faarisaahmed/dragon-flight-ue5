#include "DragonNeedsComponent.h"
#include "Core/DragonGroundCore.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHearths.h"
#include "DragonPawn.h"
#include "DragonRestraintComponent.h"
#include "DragonSky.h"
#include "DragonVents.h"
#include "DragonWorldSubsystem.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

// Fed, Wind, Wet wings, Weariness on the pawn (DragonNeedsComponent.h; Docs/Design/IMPL_M4.md §2, §3, §5).

namespace
{
	namespace DN = DragonCore::Needs;
	constexpr float CmPerM = 100.f;

	/** DragonCore::Lift's ground: the baked heightmap (CPU, bilinear; metres). */
	struct FWorldHeights final : public DragonCore::Lift::HeightQuery
	{
		const UDragonWorldSubsystem* W = nullptr;
		explicit FWorldHeights(const UDragonWorldSubsystem* InW) : W(InW) {}
		double HeightAt(double X, double Y) const override { return W ? W->HeightAt(X * CmPerM, Y * CmPerM) / CmPerM : 0.0; }
	};

	float SmoothF(float X, float A, float B)
	{
		const float T = FMath::Clamp((X - A) / (B - A), 0.f, 1.f);
		return T * T * (3.f - 2.f * T);
	}
}

UDragonNeedsComponent::UDragonNeedsComponent()
{
	PrimaryComponentTick.bCanEverTick = false;   // the pawn ticks it (after it moved)
}

void UDragonNeedsComponent::BeginPlay()
{
	Super::BeginPlay();
	bEnabled = !FParse::Param(FCommandLine::Get(), TEXT("NoNeeds"));
	bTelemetry = FParse::Param(FCommandLine::Get(), TEXT("DragonTelemetry"));
	FString TuneName;
	if (FParse::Value(FCommandLine::Get(), TEXT("Needs="), TuneName))
	{
		DN::Tuning T = DN::Tuning::Gentle;
		if (DN::TuningFromName(DragonBridge::ToStd(TuneName), T)) Model.SetTuning(T);
		else UE_LOG(LogDragon, Warning, TEXT("[Needs] -Needs=%s: not off|gentle|natural (Gentle kept)"), *TuneName);
	}
	UE_LOG(LogDragon, Log, TEXT("[Needs] %s, tuning %s"), bEnabled ? TEXT("on") : TEXT("off (-NoNeeds)"), *DragonBridge::ToF(DN::TuningName(Model.GetTuning())));
}

UDragonNeedsComponent* UDragonNeedsComponent::Get(const UObject* WorldContext)
{
	const UWorld* World = WorldContext ? WorldContext->GetWorld() : nullptr;
	const APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
	const ADragonPawn* Pawn = PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	return Pawn ? Pawn->GetNeeds() : nullptr;
}

ADragonPawn* UDragonNeedsComponent::GetPawn() const
{
	return Cast<ADragonPawn>(GetOwner());
}

void UDragonNeedsComponent::GatherVents()
{
	const ADragonVents* V = ADragonVents::Get(this);
	if (!V || !V->IsReady()) return;
	Vents.clear();
	for (int32 i = 0; i < V->NumVents(); ++i)
	{
		DragonCore::Lift::Vent Vt;
		Vt.PosM = DragonBridge::ToVec3(V->GetVentCm(i) / CmPerM);
		Vt.Strength = V->GetVentStrength(i);
		Vents.push_back(Vt);
	}
	bVentsGathered = true;
	UE_LOG(LogDragon, Log, TEXT("[Lift] %d vents for vent lift"), (int32)Vents.size());
}

void UDragonNeedsComponent::SampleWorld(const FNeedsPawnFrame& In, DN::Frame& F)
{
	const UGameInstance* GI = GetWorld() ? GetWorld()->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	const ADragonSky* Sky = ADragonSky::Get(this);
	const FVector PosCm = In.PosM * CmPerM;

	// Wind (m/s, horizontal) and lift.
	double WindX = 0.0, WindY = 0.0;
	if (Sky)
	{
		const FVector W = Sky->GetWind() / CmPerM;
		WindX = W.X;
		WindY = W.Y;
	}
	WindMS = (float)FMath::Sqrt(WindX * WindX + WindY * WindY);
	Lift = DragonCore::Lift::Sample();
	if (In.bAirborne && WS)
	{
		const FWorldHeights H(WS);
		Lift = DragonCore::Lift::At(H, Vents, DragonBridge::ToVec3(In.PosM), WindX, WindY);
	}
	else if (WS && !Vents.empty())
	{
		// On the ground: only the vent's warmth matters (no lift under his feet).
		DragonCore::Lift::VentLift(Vents, DragonBridge::ToVec3(In.PosM), WindX, WindY, DragonCore::Lift::Params(), &Lift);
		Lift.VentMS = 0.0;
	}
	F.LiftMS = Lift.TotalMS;
	F.VentHeat01 = Lift.VentHeat01;

	// Sky: rain, sun, night.
	float SunElev = 30.f;
	if (Sky)
	{
		const FDragonWeatherState& Wx = Sky->GetWeatherState();
		F.Rain01 = FMath::Clamp(Wx.Rain, 0.f, 1.f);
		SunElev = Sky->GetSunElevation();
		F.Sun01 = SmoothF(SunElev, 2.f, 20.f) * (1.f - FMath::Clamp(Wx.SunDim, 0.f, 1.f)) * (1.f - FMath::Clamp(Wx.Rain, 0.f, 1.f));
	}

	// Cold: the north's climate, height over the snow line, night.
	if (WS)
	{
		const float Climate = WS->ColdAt(PosCm.X, PosCm.Y);
		const float OverSnow = (float)FMath::Max(0.0, (PosCm.Z - WS->SnowLineAt(PosCm.X, PosCm.Y)) / CmPerM);
		const float Night = SunElev < -2.f ? 0.15f : 0.f;
		F.Cold01 = FMath::Clamp(0.7f * Climate + OverSnow / 300.f + Night * (0.3f + Climate), 0.f, 1.f);
	}

	// The warm shore: on his feet low by the sea, level, not in a lake; warmer in the sun.
	if (In.bGrounded && WS)
	{
		const double G = In.GroundZM;
		const double Hx = WS->HeightAt(PosCm.X + 300.0, PosCm.Y) / CmPerM, Hy = WS->HeightAt(PosCm.X, PosCm.Y + 300.0) / CmPerM;
		const double Slope = FMath::Max(FMath::Abs(Hx - G), FMath::Abs(Hy - G)) / 3.0;
		const bool bShore = G > 0.2 && G < 6.0 && Slope < 0.25 && !WS->IsInLake(PosCm.X, PosCm.Y, G * CmPerM) && WS->ColdAt(PosCm.X, PosCm.Y) < 0.7f;
		if (bShore) F.SandWarm01 = 0.35f + 0.65f * (float)F.Sun01;
	}

	// A lit cairn's fire.
	if (const ADragonHearths* Hearths = ADragonHearths::Get(this)) F.CairnHeat01 = Hearths->WarmthAt(PosCm);
}

void UDragonNeedsComponent::TickNeeds(float Dt, const FNeedsPawnFrame& In)
{
	if (!bEnabled)
	{
		FlightInput = FDragonNeedsInput();
		BeatRate = 1.f;
		Vignette01 = 0.f;
		return;
	}
	if (Dt <= 0.f) return;
	if (!bVentsGathered)
	{
		VentRetryS -= Dt;
		if (VentRetryS <= 0.f) { VentRetryS = 2.f; GatherVents(); }
	}

	DN::Frame F;
	F.Dt = Dt;
	// Game hours from the sky's clock; a jump (a collapse's 2 h, a load, a story's hold) is not "awake".
	if (const ADragonSky* Sky = ADragonSky::Get(this))
	{
		const float H = Sky->Hours;
		if (LastHours >= 0.f)
		{
			float D = H - LastHours;
			if (D < -12.f) D += 24.f;
			if (D > 0.f && D < 0.25f) F.GameHours = D;
		}
		LastHours = H;
	}
	F.bAirborne = In.bAirborne;
	F.bBurst = In.bBurst;
	F.bTurbo = In.bTurbo;
	F.bZoom = In.bZoom;
	F.bHover = In.bAirborne && In.SpeedMS < 3.f;
	F.bDescending = In.bAirborne && In.ClimbMS < -2.f;
	F.bCruising = In.bAirborne && !In.bBurst && In.SpeedMS <= (float)DN::CruiseMaxMS;
	F.bGrounded = In.bGrounded;
	F.bSwimming = In.bSwimming;
	F.bResting = In.bResting;
	F.bCaptive = In.bCaptive;
	F.Soak01 = In.Soak01;
	F.bSprawled = In.bSprawled;
	F.bClimbing = In.bClimbing;
	const DragonCore::Carry::Limits Load = DragonCore::Carry::LimitsFor(CarryKg);
	F.LoadWindPerS = In.bAirborne ? Load.WindPerS : 0.0;
	SampleWorld(In, F);
	LastSand01 = (float)F.SandWarm01;
	Model.Tick(F);

	// Next frame's flight input: default whenever nothing would change (the pre-M4 instructions run).
	const DN::Mods M = Model.GetMods(F.LiftMS);
	FlightInput = FDragonNeedsInput();
	if (!M.IsFlightNeutral())
	{
		FlightInput.UpdraftMS = (float)M.UpdraftMS;
		FlightInput.BurstCap01 = (float)M.BurstCap01;
		FlightInput.TurboCap01 = (float)M.TurboCap01;
		FlightInput.ClimbScale01 = (float)M.ClimbScale01;
	}
	// M4b: a load in his feet (the creel): no burst, no turbo, a lower climb (SYS_OpenWorld §4.5).
	if (CarryKg > 0.f)
	{
		if (Load.bNoBurst) { FlightInput.BurstCap01 = 0.f; FlightInput.TurboCap01 = 0.f; }
		FlightInput.ClimbScale01 *= (float)FMath::Max(Load.ClimbScale, 0.0);
	}

	// C6: the worse of the two Wearinesses shows (the hunt's exertion lives in the restraint component).
	float Wear = (float)Model.GetWeariness();
	if (const ADragonPawn* P = GetPawn())
		if (const UDragonRestraintComponent* R = P->GetRestraint()) Wear = FMath::Max(Wear, R->GetWeariness());
	BeatRate = 1.f - 0.3f * SmoothF(Wear, 30.f, 100.f);
	Vignette01 = 0.6f * SmoothF(Wear, 40.f, 100.f);
	// (the model's BeatRate/Vignette01 are the needs' own; the pawn shows the worse of the two)

	// Telemetry.
	LiftLogT -= Dt;
	if (In.bAirborne && Lift.TotalMS >= 0.3 && LiftLogT <= 0.f)
	{
		LiftLogT = 1.f;
		UE_LOG(LogDragon, Display, TEXT("[Lift] w=%.2f ridge=%.2f vent=%.2f slope=%.2f agl=%.0f wind=%.1f z=%.0f wet=%.2f updraft=%.2f"),
			Lift.TotalMS, Lift.RidgeMS, Lift.VentMS, Lift.SlopeDot, Lift.AglM, WindMS, In.PosM.Z, Model.Get().Wet, FlightInput.UpdraftMS);
	}
	NeedsLogT -= Dt;
	const bool bScripted = GetPawn() && GetPawn()->GetScriptTime() > 0.f;
	if ((bTelemetry || bScripted) && NeedsLogT <= 0.f)
	{
		NeedsLogT = 2.f;
		const DN::State& S = Model.Get();
		UE_LOG(LogDragon, Display, TEXT("[Needs] fed=%.1f wind=%.1f%s wet=%.2f wear=%.1f (awake %.1fh chill %.1f) lift=%.2f sand=%.2f cairn=%.2f vent=%.2f sprawl=%d beat=%.2f"),
			S.Fed, S.Wind, S.bWindSpent ? TEXT(" spent") : TEXT(""), S.Wet, Model.GetWeariness(), S.AwakeH, S.Chill, F.LiftMS, F.SandWarm01, F.CairnHeat01, F.VentHeat01, In.bSprawled ? 1 : 0, BeatRate);
	}
}

float UDragonNeedsComponent::Eat(float FedValue)
{
	return bEnabled ? (float)Model.Eat(FedValue) : 0.f;
}

void UDragonNeedsComponent::Soak(float Wet01)
{
	if (bEnabled) Model.Soak(Wet01);
}

void UDragonNeedsComponent::Shed(float ToWet01)
{
	if (bEnabled) Model.Shed(ToWet01);
}

void UDragonNeedsComponent::SetCarryLoad(float MassKg)
{
	CarryKg = FMath::Max(0.f, MassKg);
}

void UDragonNeedsComponent::OnRollStarted()
{
	if (bEnabled) Model.OnRollStarted();
}

void UDragonNeedsComponent::OnSlept(float Hours)
{
	if (!bEnabled) return;
	Model.OnSlept(Hours);
	UE_LOG(LogDragon, Log, TEXT("[Needs] slept %.1f h: awake %.1f h, weariness %.0f"), Hours, Model.Get().AwakeH, Model.GetWeariness());
}

void UDragonNeedsComponent::DebugSet(float Fed, float Wind, float Wet, float Weariness)
{
	DN::State& S = Model.Edit();
	if (Fed >= 0.f) S.Fed = FMath::Clamp(Fed, 0.f, 100.f);
	if (Wind >= 0.f) { S.Wind = FMath::Clamp(Wind, 0.f, 100.f); S.bWindSpent = S.Wind <= 0.f; }
	if (Wet >= 0.f) S.Wet = FMath::Clamp(Wet, 0.f, 1.f);
	if (Weariness >= 0.f) { S.Chill = FMath::Clamp(Weariness, 0.f, 100.f); S.AwakeH = FMath::Min(S.AwakeH, 6.0); }
}

DragonCore::Json UDragonNeedsComponent::CaptureData() const
{
	return Model.Get().ToJson(Model.GetTuning());
}

void UDragonNeedsComponent::RestoreData(const DragonCore::Json& J)
{
	DN::State S;
	DN::Tuning T = Model.GetTuning();
	std::string Err;
	if (!DN::State::FromJson(J, S, &T, &Err))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Needs] blob not read (%s): a fresh dragon"), *DragonBridge::ToF(Err));
		S = DN::State();
	}
	Model.Edit() = S;
	// The command line's -Needs= wins over the save's tuning (a tester's choice); else the save's.
	FString CmdTuning;
	if (!FParse::Value(FCommandLine::Get(), TEXT("Needs="), CmdTuning)) Model.SetTuning(T);
	LastHours = -1.f;
	UE_LOG(LogDragon, Log, TEXT("[Needs] restored fed=%.0f wind=%.0f wet=%.2f awake=%.1fh tuning=%s"), S.Fed, S.Wind, S.Wet, S.AwakeH, *DragonBridge::ToF(DN::TuningName(Model.GetTuning())));
}

void UDragonNeedsComponent::ResetForNewSaga()
{
	Model.Edit() = DN::State();
	LastHours = -1.f;
}
