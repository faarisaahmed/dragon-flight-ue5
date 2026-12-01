#include "DragonAtlasSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonPawn.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonAtlasCore.h"
#include "Core/DragonJson.h"
#include "Engine/World.h"
#include "HAL/IConsoleManager.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/Paths.h"
#include <string>

// DF.Atlas.* developer commands (IMPL_M3 §3, §1.3). Not in Shipping: they rewrite what he has seen.
//
//   DF.Atlas.Reveal [all|<metres>]   everything explored and sighted, or a disc of that radius round him
//   DF.Atlas.Clear                   forget the fog, the places, the trail and the heat (pins, track, ink stay)
//   DF.Atlas.Ink 0|1                 set the flag chart_inked and Mór's ink with it (1: the reveal plays at the next open)
//   DF.Atlas.Heat <x> <y> <amount>   add hunter heat at a point (metres; "here" for x uses his position)
//   DF.Atlas.Dump [path]             the state in one line, and the Atlas blob as JSON (default Saved/AtlasDump.json)

#if !UE_BUILD_SHIPPING

namespace
{
	UDragonAtlasSubsystem* AtlasConsole_For(UWorld* World, const TCHAR* Cmd)
	{
		if (!World || !World->IsGameWorld())
		{
			UE_LOG(LogDragon, Warning, TEXT("[Atlas] %s: only in a running game"), Cmd);
			return nullptr;
		}
		UDragonAtlasSubsystem* Atlas = UDragonAtlasSubsystem::Get(World);
		if (!Atlas) UE_LOG(LogDragon, Warning, TEXT("[Atlas] %s: no atlas subsystem"), Cmd);
		return Atlas;
	}

	bool AtlasConsole_PawnPos(UWorld* World, FVector& OutM)
	{
		const ADragonPawn* Pawn = World ? Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(World, 0)) : nullptr;
		if (!Pawn) return false;
		OutM = Pawn->GetPosM();
		return true;
	}

	void RevealCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonAtlasSubsystem* Atlas = AtlasConsole_For(World, TEXT("DF.Atlas.Reveal"));
		if (!Atlas) return;
		if (Args.Num() == 0 || Args[0].Equals(TEXT("all"), ESearchCase::IgnoreCase))
		{
			Atlas->RevealAll();
			UE_LOG(LogDragon, Log, TEXT("[Atlas] DF.Atlas.Reveal: everything explored and sighted"));
			return;
		}
		const double RadiusM = FCString::Atod(*Args[0]);
		FVector P;
		if (RadiusM <= 0.0 || !AtlasConsole_PawnPos(World, P))
		{
			UE_LOG(LogDragon, Warning, TEXT("[Atlas] DF.Atlas.Reveal [all|<metres>]: needs a positive radius and the dragon"));
			return;
		}
		// Through the public state: a copy stamped and handed back (the fog is recomposed whole; a debug path).
		DragonCore::Atlas::AtlasStateData D = Atlas->GetData();
		D.Explored.StampDisc(P.X, P.Y, RadiusM, 255);
		D.Sighted.StampDisc(P.X, P.Y, RadiusM, 255);
		Atlas->SetDataForShot(D);
		UE_LOG(LogDragon, Log, TEXT("[Atlas] DF.Atlas.Reveal: %.0f m round (%.0f, %.0f)"), RadiusM, P.X, P.Y);
	}

	void ClearCmd(const TArray<FString>& /*Args*/, UWorld* World)
	{
		UDragonAtlasSubsystem* Atlas = AtlasConsole_For(World, TEXT("DF.Atlas.Clear"));
		if (!Atlas) return;
		Atlas->ClearAll();
		UE_LOG(LogDragon, Log, TEXT("[Atlas] DF.Atlas.Clear: the fog, places, trail and heat forgotten"));
	}

	void InkCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonAtlasSubsystem* Atlas = AtlasConsole_For(World, TEXT("DF.Atlas.Ink"));
		if (!Atlas) return;
		const bool bOn = Args.Num() == 0 ? !Atlas->IsInked() : FCString::Atoi(*Args[0]) != 0;
		// The flag first: the atlas watches it (1 Hz) and would ink again from a flag left at 1.
		if (UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(World)) WS->SetFlag(FName(TEXT("chart_inked")), bOn ? 1 : 0);
		Atlas->ForceInked(bOn);
		UE_LOG(LogDragon, Log, TEXT("[Atlas] DF.Atlas.Ink: %s"), bOn ? TEXT("Mor's ink (the reveal plays at the next chart open)") : TEXT("charcoal"));
	}

	void HeatCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonAtlasSubsystem* Atlas = AtlasConsole_For(World, TEXT("DF.Atlas.Heat"));
		if (!Atlas) return;
		FVector P = FVector::ZeroVector;
		double Amount = 0.0;
		if (Args.Num() >= 1 && Args[0].Equals(TEXT("here"), ESearchCase::IgnoreCase))
		{
			if (!AtlasConsole_PawnPos(World, P)) { UE_LOG(LogDragon, Warning, TEXT("[Atlas] DF.Atlas.Heat here: no dragon")); return; }
			Amount = Args.Num() >= 2 ? FCString::Atod(*Args[1]) : 1.0;
		}
		else if (Args.Num() >= 3)
		{
			P.X = FCString::Atod(*Args[0]);
			P.Y = FCString::Atod(*Args[1]);
			Amount = FCString::Atod(*Args[2]);
		}
		else
		{
			UE_LOG(LogDragon, Warning, TEXT("[Atlas] DF.Atlas.Heat <x> <y> <amount> | here [amount]"));
			return;
		}
		DragonCore::Atlas::AtlasStateData D = Atlas->GetData();
		D.Heat.Add(P.X, P.Y, Amount);
		Atlas->SetDataForShot(D);
		UE_LOG(LogDragon, Log, TEXT("[Atlas] DF.Atlas.Heat: +%.2f at (%.0f, %.0f) -> %.2f (level %d)"), Amount, P.X, P.Y,
			D.Heat.At(P.X, P.Y), DragonCore::Atlas::HeatGrid::LevelOf(D.Heat.At(P.X, P.Y)));
	}

	void DumpCmd(const TArray<FString>& Args, UWorld* World)
	{
		UDragonAtlasSubsystem* Atlas = AtlasConsole_For(World, TEXT("DF.Atlas.Dump"));
		if (!Atlas) return;
		// A relative path is the project's (as DF.SaveDump): the process's working directory is the engine's.
		FString Path = Args.Num() > 0 ? Args[0].TrimQuotes() : FPaths::ProjectSavedDir() / TEXT("AtlasDump.json");
		if (FPaths::IsRelative(Path)) Path = FPaths::ConvertRelativePathToFull(FPaths::ProjectDir() / Path);
		const std::string Text = Atlas->CaptureData().Dump(1);
		const bool bOk = DragonBridge::WriteFileUtf8(Path, Text);
		UE_LOG(LogDragon, Log, TEXT("[Atlas] %s"), *Atlas->DescribeForReport());
		UE_LOG(LogDragon, Log, TEXT("[Atlas] blob %d bytes %s %s"), (int32)Atlas->CaptureData().Dump().size(), bOk ? TEXT("->") : TEXT("NOT written to"), *Path);
	}

	FAutoConsoleCommandWithWorldAndArgs GAtlasRevealCmd(TEXT("DF.Atlas.Reveal"),
		TEXT("DF.Atlas.Reveal [all|<metres>]: everything explored and sighted, or a disc of that radius round the dragon."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&RevealCmd));
	FAutoConsoleCommandWithWorldAndArgs GAtlasClearCmd(TEXT("DF.Atlas.Clear"),
		TEXT("Forget the chart's fog, places, trail and heat (pins, the track and the ink stay)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&ClearCmd));
	FAutoConsoleCommandWithWorldAndArgs GAtlasInkCmd(TEXT("DF.Atlas.Ink"),
		TEXT("DF.Atlas.Ink 0|1: set the flag chart_inked and the chart's ink with it (toggles without an argument)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&InkCmd));
	FAutoConsoleCommandWithWorldAndArgs GAtlasHeatCmd(TEXT("DF.Atlas.Heat"),
		TEXT("DF.Atlas.Heat <x> <y> <amount> | here [amount]: add hunter heat at a point (metres)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&HeatCmd));
	FAutoConsoleCommandWithWorldAndArgs GAtlasDumpCmd(TEXT("DF.Atlas.Dump"),
		TEXT("DF.Atlas.Dump [path]: log the chart's state and write the Atlas blob as JSON (default Saved/AtlasDump.json)."),
		FConsoleCommandWithWorldAndArgsDelegate::CreateStatic(&DumpCmd));
}

#endif
