#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHoard.h"
#include "DragonIds.h"
#include "DragonWorldStateSubsystem.h"
#include "Core/DragonStickWallCore.h"
#include "Engine/World.h"

// M6a (IMPL_M6 §6.1): the Folk ▸ Tíund leaf. What he knows of the Tithe, as entries the codex page lays out like the
// Hoard's (a name and up to three lines): their Reach on the isles, where they are hottest for him, what their wall of
// sticks holds and which doctrines it has sent for, the Hands he has met (Gauti and his hounds, Kolbeinn), and the
// gear he has read. Text from Content/UI/Strings/UI/hunt.csv (ui.hunt.folk.*).

namespace DragonHuntFolk
{
	void Gather(UWorld* World, TArray<DragonHoard::FItem>& Out);
}

void DragonHuntFolk::Gather(UWorld* World, TArray<DragonHoard::FItem>& Out)
{
	namespace HW = DragonCore::Hunt::Wall;
	const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World);
	const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(World);
	if (!Hunt) return;
	const HW::StickWall& W = Hunt->GetWall();
	auto Flag = [WS](const TCHAR* N) { return WS ? WS->GetFlag(FName(N)) : 0; };

	// The Tíund: Reach, Heat, the wall
	{
		DragonHoard::FItem I;
		I.Id = FName(TEXT("folk_tiund"));
		I.Name = FDragonStrings::Get(TEXT("ui.hunt.folk.tiund"));
		const int32 R = FMath::Clamp(W.GetStoryReach(), 0, 4);
		FFormatNamedArguments A;
		A.Add(TEXT("n"), FText::AsNumber(R));
		A.Add(TEXT("name"), FDragonStrings::Get(FName(*FString::Printf(TEXT("ui.hunt.folk.reach%d"), R))));
		A.Add(TEXT("what"), FDragonStrings::Get(FName(*FString::Printf(TEXT("ui.hunt.folk.reach%d.what"), R))));
		I.Lines[0] = FDragonStrings::Format(TEXT("ui.hunt.folk.reach"), A);
		TArray<TPair<double, FString>> Hot;
		for (const auto& KV : W.HeatMap()) if (KV.second >= 0.5) Hot.Add(TPair<double, FString>(KV.second, DragonBridge::ToF(KV.first)));
		Hot.Sort([](const TPair<double, FString>& L, const TPair<double, FString>& Rr) { return L.Key > Rr.Key; });
		if (Hot.Num())
		{
			TArray<FString> Names;
			for (int32 k = 0; k < Hot.Num() && k < 3; ++k)
				Names.Add(FString::Printf(TEXT("%s (%d)"), *FDragonIds::Display(FName(*Hot[k].Value)).ToString(), FMath::FloorToInt32(Hot[k].Key)));
			FFormatNamedArguments H;
			H.Add(TEXT("isles"), FText::FromString(FString::Join(Names, TEXT(", "))));
			I.Lines[1] = FDragonStrings::Format(TEXT("ui.hunt.folk.heat"), H);
		}
		else I.Lines[1] = FDragonStrings::Get(TEXT("ui.hunt.folk.heat_none"));
		const HW::Reading& Rd = W.Read();
		if (Rd.Sticks > 0)
		{
			FFormatNamedArguments S;
			S.Add(TEXT("n"), FText::AsNumber(Rd.Sticks));
			S.Add(TEXT("when"), FDragonStrings::Get(Rd.NightFrac >= 0.5 ? TEXT("ui.hunt.folk.when.night") : TEXT("ui.hunt.folk.when.day")));
			I.Lines[2] = FDragonStrings::Format(TEXT("ui.hunt.folk.wall"), S);
		}
		Out.Add(I);
	}
	// Doctrines: arrived, and on their way
	{
		TArray<FString> Arrived, Coming;
		for (int32 d = 0; d < (int32)HW::Doctrine::Count; ++d)
		{
			const HW::Doctrine D = (HW::Doctrine)d;
			const HW::DoctrineState& S = W.GetDoctrine(D);
			if (!S.bUnlocked) continue;
			const FString Line = FDragonStrings::Get(FName(*(TEXT("ui.hunt.doctrine.") + DragonBridge::ToF(HW::DoctrineId(D))))).ToString();
			const FString Short = Line.Left(Line.Find(TEXT(":")) >= 0 ? Line.Find(TEXT(":")) : Line.Len());
			(S.bArrived ? Arrived : Coming).Add(Short);
		}
		if (Arrived.Num() || Coming.Num())
		{
			DragonHoard::FItem I;
			I.Id = FName(TEXT("folk_doctrines"));
			I.Name = FDragonStrings::Get(TEXT("ui.hunt.doctrine.title"));
			if (Arrived.Num()) { FFormatNamedArguments A; A.Add(TEXT("list"), FText::FromString(FString::Join(Arrived, TEXT(", ")))); I.Lines[0] = FDragonStrings::Format(TEXT("ui.hunt.folk.doctrines"), A); }
			if (Coming.Num()) { FFormatNamedArguments A; A.Add(TEXT("list"), FText::FromString(FString::Join(Coming, TEXT(", ")))); I.Lines[Arrived.Num() ? 1 : 0] = FDragonStrings::Format(TEXT("ui.hunt.folk.coming"), A); }
			Out.Add(I);
		}
	}
	// The Hands he has met
	if (Flag(TEXT("folk.gauti")) || Flag(TEXT("hounds.bayed")))
	{
		DragonHoard::FItem I;
		I.Id = FName(TEXT("folk_gauti"));
		I.Name = FDragonStrings::Get(TEXT("ui.hunt.folk.gauti"));
		I.Lines[0] = FDragonStrings::Get(TEXT("ui.hunt.folk.gauti.1"));
		I.Lines[1] = FDragonStrings::Get(TEXT("ui.hunt.folk.gauti.2"));
		I.Lines[2] = FDragonStrings::Get(TEXT("ui.hunt.folk.gauti.3"));
		Out.Add(I);
	}
	if (Flag(TEXT("folk.kolbeinn")))
	{
		DragonHoard::FItem I;
		I.Id = FName(TEXT("folk_kolbeinn"));
		I.Name = FDragonStrings::Get(TEXT("ui.hunt.folk.kolbeinn"));
		I.Lines[0] = FDragonStrings::Get(TEXT("ui.hunt.folk.kolbeinn.1"));
		Out.Add(I);
	}
	// Gear read
	{
		DragonHoard::FItem I;
		I.Id = FName(TEXT("folk_gear"));
		I.Name = FDragonStrings::Get(TEXT("ui.hunt.folk.gear"));
		int32 L = 0;
		for (const TCHAR* G : { TEXT("fleyg"), TEXT("sinker"), TEXT("harpoon") })
			if (Flag(*(FString(TEXT("gear.")) + G)) && L < 3) I.Lines[L++] = FDragonStrings::Get(FName(*(FString(TEXT("ui.hunt.gear.")) + G)));
		if (L == 0) I.Lines[0] = FDragonStrings::Get(TEXT("ui.hunt.folk.gear.none"));
		Out.Add(I);
	}
}
