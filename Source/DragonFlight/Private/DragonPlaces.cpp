#include "DragonPlaces.h"
#include "DragonStoryDirector.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonDialogue.h"
#include "DragonIds.h"
#include "DragonPawn.h"
#include "DragonPlacesSubsystem.h"
#include "DragonWorldStateSubsystem.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include <vector>

// The places near him, perch-and-listen, the islanders' watch (DragonPlaces.h; Docs/Design/IMPL_M4.md §11.3).

namespace
{
	namespace DPl = DragonCore::Places;
	namespace DPe = DragonCore::Perch;
	namespace DAp = DragonCore::Approach;
	constexpr float ProbeEveryS = 0.25f;   // 4 Hz
}

UDragonPlacesComponent::UDragonPlacesComponent()
{
	PrimaryComponentTick.bCanEverTick = false;   // the pawn ticks it after it moved
}

void UDragonPlacesComponent::BeginPlay()
{
	Super::BeginPlay();
	bTelemetry = FParse::Param(FCommandLine::Get(), TEXT("DragonTelemetry"));
}

ADragonPawn* UDragonPlacesComponent::GetPawn() const { return Cast<ADragonPawn>(GetOwner()); }

bool UDragonPlacesComponent::IsOnPerchTop(const FVector& PosM) const
{
	if (!PerchedOn) return true;
	return FVector::Dist2D(PosM, FVector(PerchedOn->PosM.X, PerchedOn->PosM.Y, 0.0)) <= PerchedOn->RadiusM + DPe::LeaveRadiusExtraM;
}

void UDragonPlacesComponent::Say(const std::string& Key, float Seconds, const TCHAR* Tag)
{
	const FText Text = FDragonStrings::Get(FName(*DragonBridge::ToF(Key)));
	LastLine = Text.ToString();
	if (UDragonDialogueSubsystem* D = UDragonDialogueSubsystem::Get(this)) D->SayText(NAME_None, Text, Seconds);
	UE_LOG(LogDragon, Display, TEXT("%s %s: %s"), Tag, *DragonBridge::ToF(Key), *LastLine);
}

void UDragonPlacesComponent::RunProbe()
{
	ADragonPawn* Pawn = GetPawn();
	const UDragonPlacesSubsystem* PS = UDragonPlacesSubsystem::Get(this);
	if (!Pawn || !PS || !PS->IsLoaded()) return;
	const DPl::Index& Idx = PS->GetIndex();
	const DragonCore::Vec3 P = DragonBridge::ToVec3(Pawn->GetPosM());
	Probe = DPe::Probe(Idx, P);
	// The assist: in the air (not carrying, not already flaring onto one), slow, near a reachable top.
	AssistPerch = nullptr;
	if (!Pawn->IsGrounded() && !Pawn->IsPerchArc() && !Pawn->IsCarrying() && !Pawn->IsCaptive())
		AssistPerch = DPe::PickPerch(Idx, P, Pawn->GetSpeedMS());
	if (bTelemetry)
	{
		auto Id = [](const DPl::Place* Pl) { return Pl ? DragonBridge::ToF(Pl->Id) : FString(TEXT("-")); };
		const FString Near = FString::Printf(TEXT("perch=%s view=%s stone=%s cairn=%s lair=%s in=%s"), *Id(Probe.Perch), *Id(Probe.View), *Id(Probe.Stone),
			*Id(Probe.Cairn), *Id(Probe.Lair), Probe.Settlement ? *DragonBridge::ToF(Probe.Settlement->Id) : TEXT("-"));
		if (Near != LastNear) { LastNear = Near; UE_LOG(LogDragon, Display, TEXT("[Places] near %s"), *Near); }
	}
}

void UDragonPlacesComponent::TickPlaces(float Dt)
{
	ADragonPawn* Pawn = GetPawn();
	if (!Pawn || Dt <= 0.f) return;
	ProbeT -= Dt;
	Accum += Dt;
	if (ProbeT > 0.f) return;
	ProbeT = ProbeEveryS;
	const float StepS = Accum;
	Accum = 0.f;
	RunProbe();

	// The islanders of the settlement he is in, watching from its middle (STORY_BIBLE §5.3: Fear shows as doors
	// barring and a dog barking; SYS_OpenWorld §10.2 Wary: "stop and stare").
	const DPl::Settlement* St = Probe.Settlement;
	if (St != LastSettlement) { Islanders.Reset(); LastSettlement = St; LastLevel = DAp::Level::Calm; }
	DAp::Stimulus S;
	if (St)
	{
		// People are about the houses: the nearest building (its plot) less a yard. On a roof (perched, or flaring onto
		// one) he is above them: they hear him, they do not see him, so never nearer than 18 m.
		const UDragonPlacesSubsystem* PS = UDragonPlacesSubsystem::Get(this);
		FVector Near(St->CentreM.X, St->CentreM.Y, St->CentreM.Z);
		double Best = 1e18;
		if (PS)
		{
			std::vector<const DPl::Plot*> Plots;
			PS->GetIndex().PlotsOf(St->Id, Plots);
			for (const DPl::Plot* Pl : Plots)
			{
				const double D = FVector::Dist2D(Pawn->GetPosM(), FVector(Pl->PosM.X, Pl->PosM.Y, 0.0));
				if (D < Best) { Best = D; Near = FVector(Pl->PosM.X, Pl->PosM.Y, Pl->PosM.Z); }
			}
		}
		S = Pawn->MakeStimulus(Near);
		S.DistM = FMath::Max(0.0, S.DistM - 6.0);
		// Perched on a roof, flaring onto one, or gliding silently over the roofs: heard, not seen.
		const bool bOverhead = Pawn->IsPerched() || Pawn->IsPerchArc() || (!Pawn->IsGrounded() && Pawn->GetSpeedMS() < 15.f && Pawn->GetAGL() > 4.f);
		if (bOverhead) S.DistM = FMath::Max(S.DistM, 18.0);
		Islanders.Tick(DAp::Islander(), S, StepS);
		if (Islanders.Get() != LastLevel)
		{
			UE_LOG(LogDragon, Display, TEXT("[Approach] %s islanders %s (loudness %.2f, %.0f m, %.0f m/s)"), *DragonBridge::ToF(St->Id),
				ANSI_TO_TCHAR(DAp::LevelName(Islanders.Get())), DAp::Loudness(S), S.DistM, S.SpeedMS);
			LastLevel = Islanders.Get();
		}
	}

	// Perch-and-listen.
	const FName PerchId = Pawn->GetPerchId();
	const DPl::Place* On = nullptr;
	if (!PerchId.IsNone())
		if (const UDragonPlacesSubsystem* PS = UDragonPlacesSubsystem::Get(this)) On = PS->FindPlace(PerchId);
	if (On != PerchedOn)
	{
		PerchedOn = On;
		RoofThumpS = 0.f;
		if (On)
		{
			// The house under him heard him land if he came down hard, or loud (a thump, a spark, flat out).
			DAp::Stimulus Here = Pawn->MakeStimulus(Pawn->GetPosM());
			Here.SinceLandS = 0.0;
			Here.LandSinkMS = FMath::Max((double)Here.LandSinkMS, 0.0);
			const double L = DAp::Loudness(Here);
			if (L > 1.25) RoofThumpS = 4.f;
			const DPl::Settlement* Home = St ? St : nullptr;
			const bool bHall = On->Has(DPl::Flag::Roof) && !On->NameId.empty() && On->NameId == "place_fjallskali";
			const std::string Pool = Home ? DPe::PoolFor(Home->Id, Home->Type, bHall) : std::string("croft");
			const int64 Day = UDragonWorldStateSubsystem::Get(this) ? UDragonWorldStateSubsystem::Get(this)->GetDay() : 0;
			Listener.Begin(On->Id, Pool, Day);
			UE_LOG(LogDragon, Display, TEXT("[Listen] on %s (%s%s) in %s: pool %s, arrival loudness %.2f"), *DragonBridge::ToF(On->Id),
				On->Has(DPl::Flag::Roof) ? TEXT("roof") : TEXT("perch"), On->Has(DPl::Flag::Listen) ? TEXT(", listen") : TEXT(""),
				Home ? *DragonBridge::ToF(Home->Id) : TEXT("-"), *DragonBridge::ToF(Pool), L);
		}
		else Listener = DPe::Listener();
	}
	if (On)
	{
		RoofThumpS = FMath::Max(0.f, RoofThumpS - StepS);
		DPe::ListenFrame F;
		F.Dt = bHurry && Listener.LinesSaid() == 0 ? FMath::Max(StepS, 3.f) : StepS;
		F.bPerched = Pawn->IsPerched();
		F.bListenPerch = On->Has(DPl::Flag::Listen) || (On->Has(DPl::Flag::Roof) && St != nullptr);
		F.bStill = FMath::Abs(Pawn->GetWalkSpeed()) < 0.3f && !Pawn->IsAiming();
		F.Islanders = RoofThumpS > 0.f ? DAp::Level::Flee : Islanders.Get();
		std::string Key;
		const DPe::Listener::Event E = Listener.Tick(F, Key);
		// M5: a story Listen beat (or a scene) has the house's voices: the ambient pool waits (IMPL_M5 §5.6).
		const UDragonStoryDirector* SDir = UDragonStoryDirector::Get(this);
		if (E == DPe::Listener::Event::Line && SDir && SDir->WantsQuietAmbient()) { /* the story's lines play instead */ }
		else if (E == DPe::Listener::Event::Line)
		{
			++ListenLines;
			Say(Key, 6.0f, *FString::Printf(TEXT("[Listen] %s %s"), *DragonBridge::ToF(On->Id), *DragonBridge::ToF(Listener.GetPool())));
		}
		else if (E == DPe::Listener::Event::Hush) Say(Key, 4.0f, *FString::Printf(TEXT("[Listen] %s hushed"), *DragonBridge::ToF(On->Id)));
	}

	// Ambient barks near a settlement, when he is low and slow (or the alarm, at once).
	{
		const bool bLowSlow = Pawn->GetAGL() < 60.f && Pawn->GetSpeedMS() < 15.f;
		std::string Key;
		if (!On && Barker.Tick(StepS, St != nullptr, bLowSlow, Islanders.Get(), Key)) Say(Key, 4.0f, TEXT("[Bark]"));
	}
}
