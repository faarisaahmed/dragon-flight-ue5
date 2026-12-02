#include "UI/DragonAtlasFake.h"

#include "Core/DragonAtlasCore.h"
#include "Core/DragonPlacesCore.h"
#include "DragonAtlasSubsystem.h"
#include "DragonCoreBridge.h"
#include "DragonFlight.h"
#include "DragonIds.h"
#include "DragonPlacesSubsystem.h"
#include "Engine/World.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "UI/Chart/DragonChartPainter.h"
#include "UI/DragonUISettings.h"

// Deterministic chart states for the -UiFake gallery (IMPL_M3 §7.2): a shot of Mór's Chart must not
// depend on how far the test machine's dragon has flown. Build is world-free (the island table below
// is World.json's, by id); Apply adds the baked places the fake flight passed (Places.json is data,
// so that is deterministic too), installs the state, and holds the chart's view and the minimap
// setting until Restore. The chart widget and the minimap read the held view through
// DragonAtlasFakeLink (bottom of this file).

namespace
{
	namespace Atlas = DragonCore::Atlas;

	constexpr double FakeAglM = 300.0;          // the fake flight's height (Re 890 m, Rs 4900 m)
	constexpr double FakeStepM = 40.0;
	constexpr double FakeT0 = 1.0e7;            // trail clock: far ahead of any real playtime, so ages count from the newest point
	constexpr double SightWithinM = 14000.0;
	constexpr int64 FakeInkedDay = 3;

	/** The isles by id with their World.json centre (UE metres) and radius: the fake flight's discovery table. */
	struct FIsle { const TCHAR* Id; double X, Y, R; };
	const FIsle GIsles[] = {
		{ TEXT("isle_vardey"), 0, -5850, 4800 }, { TEXT("isle_glodfell"), -11925, -6750, 2850 }, { TEXT("isle_grasey"), -18450, -6075, 2250 },
		{ TEXT("isle_skarfasker"), 10575, -8550, 1860 }, { TEXT("isle_kaupangr"), 18450, -5175, 1800 }, { TEXT("isle_hjallnes"), 15075, -225, 4050 },
		{ TEXT("isle_hrimey"), -16425, -15750, 4350 }, { TEXT("isle_fuglabjarg"), -6750, -17775, 2850 }, { TEXT("isle_myrey"), -7650, -12375, 2460 },
		{ TEXT("isle_isasandr"), 3375, -18675, 2550 }, { TEXT("isle_kopey"), 11925, -18225, 2700 }, { TEXT("isle_rostungsey"), 10575, -14175, 1560 },
		{ TEXT("isle_jadarey"), 18225, -12150, 2850 }, { TEXT("isle_hvitserkr"), -18000, 1575, 3450 }, { TEXT("isle_hellisey"), -10575, 675, 1800 },
		{ TEXT("isle_saetrey"), -9900, 7650, 4050 }, { TEXT("isle_lyngey"), -15525, 8325, 1860 }, { TEXT("isle_kistan"), -19125, 10575, 1440 },
		{ TEXT("isle_lundr"), 5625, 6750, 2400 }, { TEXT("isle_mavastakkr"), 7650, 11475, 340 }, { TEXT("isle_varpa"), 11925, 10350, 480 },
		{ TEXT("isle_hagey"), -2025, 9900, 1560 }, { TEXT("isle_langeyrr"), 19350, 3600, 2100 }, { TEXT("isle_brennisteinsey"), 19350, 9225, 2400 },
		{ TEXT("isle_urdey"), -2250, 13950, 1950 }, { TEXT("isle_skogey"), 1350, 15300, 2280 }, { TEXT("isle_inis_chaorainn"), -8775, 17325, 2400 },
		{ TEXT("isle_inis_ghiuthais"), -15750, 14625, 2850 }, { TEXT("isle_eilean_nan_eas"), -17775, 18675, 2550 }, { TEXT("isle_selvaer"), -2925, 20025, 1800 },
		{ TEXT("isle_nalin"), 6525, 20250, 1320 }, { TEXT("isle_hamarsey"), 20025, 19575, 1680 }, { TEXT("isle_ketill"), 13050, 17100, 1800 },
	};

	// Named spots (UE metres; STORY_BIBLE §4, §11.3; Hunt.json for the camp).
	const FVector2D GVardvik(-40.0, -2050.0);
	const FVector2D GHarbourMouth(-130.0, -1150.0);          // between Mjóstakkr and Gylta
	const FVector2D GLundrCamp(4230.0, 6962.0);
	const FVector2D GMavastakkr(7650.0, 11475.0);
	const FVector2D GSildargrunn(9360.0, 10440.0);
	const FVector2D GHvitserkrShore(-16800.0, 3200.0);

	/** The fake flights: Varðvík -> Lundr -> Hagey -> Ketill (a played saga), the prologue's charcoal, and the minimap's approach. */
	void Waypoints(EDragonAtlasScene Scene, TArray<FVector2D>& Out)
	{
		Out.Reset();
		switch (Scene)
		{
		case EDragonAtlasScene::Charcoal:
			Out = { FVector2D(-19125.0, 10575.0), FVector2D(-18700.0, 6200.0), FVector2D(-18000.0, 1575.0), FVector2D(-12500.0, 3400.0),
				FVector2D(-4000.0, 7600.0), FVector2D(3500.0, 9800.0), GSildargrunn };
			break;
		case EDragonAtlasScene::Minimap:
			Out = { FVector2D(-2025.0, 9900.0), FVector2D(1800.0, 5200.0), FVector2D(600.0, 1200.0), FVector2D(-130.0, -300.0), GHarbourMouth };
			break;
		default:
			Out = { GVardvik, GHarbourMouth, FVector2D(4500.0, 1800.0), FVector2D(5625.0, 6750.0), GLundrCamp, FVector2D(-2025.0, 9900.0),
				FVector2D(1350.0, 13200.0), FVector2D(13050.0, 17100.0) };
			break;
		}
	}

	FString Preset(int32 I)
	{
		static const TCHAR* Keys[8] = { TEXT("ui.chart.pin_preset.0"), TEXT("ui.chart.pin_preset.1"), TEXT("ui.chart.pin_preset.2"),
			TEXT("ui.chart.pin_preset.3"), TEXT("ui.chart.pin_preset.4"), TEXT("ui.chart.pin_preset.5"), TEXT("ui.chart.pin_preset.6"),
			TEXT("ui.chart.pin_preset.7") };
		return FDragonStrings::Get(Keys[FMath::Clamp(I, 0, 7)]).ToString();
	}

	/** What Apply saved and what the widgets read while a scene is applied. */
	struct FFakeState
	{
		EDragonAtlasScene Scene = EDragonAtlasScene::None;
		EDragonChartStyle Style = EDragonChartStyle::Ink;
		FVector2D CentreUV = FVector2D(0.5, 0.5);
		float Zoom = 1.f;
		bool bSaved = false;
		Atlas::AtlasStateData Saved;
		bool bMinimapSaved = false;
		bool bSavedMinimap = false;
	};

	FFakeState& State()
	{
		static FFakeState S;
		return S;
	}

	const TCHAR* SceneName(EDragonAtlasScene Scene)
	{
		switch (Scene)
		{
		case EDragonAtlasScene::InkZ1: return TEXT("ink_z1");
		case EDragonAtlasScene::InkZ4: return TEXT("ink_z4");
		case EDragonAtlasScene::EagleZ1: return TEXT("eagle_z1");
		case EDragonAtlasScene::EagleZ4: return TEXT("eagle_z4");
		case EDragonAtlasScene::Charcoal: return TEXT("charcoal");
		case EDragonAtlasScene::Minimap: return TEXT("minimap");
		default: return TEXT("none");
		}
	}

	/** The baked places and settlements the fake flight passed: discovered where explored, sighted where sighted. */
	void AddPlaces(UWorld* World, Atlas::AtlasStateData& D, int64 Day)
	{
		const UDragonPlacesSubsystem* Places = UDragonPlacesSubsystem::Get(World);
		if (!Places || !Places->IsLoaded()) return;
		const DragonCore::Places::Index& Idx = Places->GetIndex();
		auto Mark = [&D, Day](const std::string& Id, double X, double Y)
		{
			if (D.Explored.Sample(X, Y) >= 200.0) D.Places.Discover(Id, Day);
			else if (D.Sighted.Sample(X, Y) >= 40.0) D.Places.Sight(Id);
		};
		for (const DragonCore::Places::Place& P : Idx.GetPlaces())
		{
			using K = DragonCore::Places::Kind;
			if (P.K == K::Perch || P.K == K::LairCandidate) continue;
			Mark(P.Id, P.PosM.X, P.PosM.Y);
		}
		for (const DragonCore::Places::Settlement& S : Idx.GetSettlements()) Mark(S.Id, S.CentreM.X, S.CentreM.Y);
	}
}

// Read by ChartView.cpp and HudMinimap.cpp (declared there): the held view and pose while a scene is applied.
namespace DragonAtlasFakeLink
{
	bool ChartView(EDragonChartStyle& OutStyle, FVector2D& OutCentreUV, float& OutZoom)
	{
		const FFakeState& S = State();
		if (S.Scene == EDragonAtlasScene::None || S.Scene == EDragonAtlasScene::Minimap) return false;
		OutStyle = S.Style;
		OutCentreUV = S.CentreUV;
		OutZoom = S.Zoom;
		return true;
	}

	bool MinimapPose(FVector2D& OutCentreM, float& OutHeadingRad, float& OutAglM)
	{
		if (State().Scene != EDragonAtlasScene::Minimap) return false;
		// Over Varðvík's harbour mouth at 120 m, heading north into the bay (UE yaw -90 degrees).
		// (M3 round 2) -UiMinimapHeading=<compass deg> turns him, to check the disc is heading-up.
		OutCentreM = GHarbourMouth;
		float Deg = 0.f;
		FParse::Value(FCommandLine::Get(), TEXT("UiMinimapHeading="), Deg);
		OutHeadingRad = FMath::DegreesToRadians(Deg - 90.f);
		OutAglM = 120.f;
		return true;
	}
}

EDragonAtlasScene FDragonAtlasFake::SceneForShot(const FString& Base)
{
	// Base names, tolerant of the gallery's res tag ("ui_chart_ink_z1_1080").
	struct FName2Scene { const TCHAR* Name; EDragonAtlasScene Scene; };
	static const FName2Scene Map[] = {
		{ TEXT("ui_chart_ink_z1"), EDragonAtlasScene::InkZ1 }, { TEXT("ui_chart_ink_z4"), EDragonAtlasScene::InkZ4 },
		{ TEXT("ui_chart_eagle_z1"), EDragonAtlasScene::EagleZ1 }, { TEXT("ui_chart_eagle_z4"), EDragonAtlasScene::EagleZ4 },
		{ TEXT("ui_chart_charcoal"), EDragonAtlasScene::Charcoal }, { TEXT("ui_minimap"), EDragonAtlasScene::Minimap } };
	for (const FName2Scene& E : Map)
		if (Base.Equals(E.Name) || Base.StartsWith(FString(E.Name) + TEXT("_"))) return E.Scene;
	return EDragonAtlasScene::None;
}

void FDragonAtlasFake::Build(EDragonAtlasScene Scene, Atlas::AtlasStateData& Out)
{
	Out = Atlas::AtlasStateData();
	if (Scene == EDragonAtlasScene::None) return;
	const bool bCharcoal = Scene == EDragonAtlasScene::Charcoal;

	// Fly the waypoints in 40 m steps: a fog stamp and a trail offer at every step (2 s apart on the trail clock).
	TArray<FVector2D> Way;
	Waypoints(Scene, Way);
	TArray<FVector2D> Steps;
	Steps.Add(Way[0]);
	for (int32 w = 1; w < Way.Num(); ++w)
	{
		const FVector2D A = Way[w - 1], B = Way[w];
		const int32 N = FMath::Max(1, FMath::CeilToInt((float)(FVector2D::Distance(A, B) / FakeStepM)));
		for (int32 k = 1; k <= N; ++k) Steps.Add(FMath::Lerp(A, B, (double)k / N));
	}
	double T = FakeT0;
	for (const FVector2D& P : Steps)
	{
		Atlas::StampView(Out, P.X, P.Y, FakeAglM, 1.0);
		Out.Breadcrumbs.Offer(P.X, P.Y, T);
		T += Atlas::TrailEveryS;
	}

	// Isles: discovered when the flight passed over them, sighted within 14 km.
	const int64 Days = bCharcoal ? 1 : FakeInkedDay;
	for (const FIsle& I : GIsles)
	{
		double Best = TNumericLimits<double>::Max();
		int32 BestStep = 0;
		for (int32 s = 0; s < Steps.Num(); s += 4)
		{
			const double D = FVector2D::Distance(Steps[s], FVector2D(I.X, I.Y));
			if (D < Best) { Best = D; BestStep = s; }
		}
		const std::string Id = DragonBridge::ToStd(FString(I.Id));
		if (Best < I.R * 0.85) Out.Places.Discover(Id, 1 + (int64)((Days - 1) * BestStep / FMath::Max(Steps.Num() - 1, 1)));
		else if (Best < I.R + SightWithinM)
		{
			// (M3 round 2: isles 14 km off were "sighted" with no sighted fog over them, so the chart showed a
			// "?" on blank vellum) sighted only where the fake flight's Sighted grid reached it, as in the game
			bool bSighted = Out.Sighted.Sample(I.X, I.Y) >= 40.0;
			for (int32 k = 0; k < 8 && !bSighted; ++k)
			{
				const double A = k * UE_DOUBLE_PI / 4.0;
				bSighted = Out.Sighted.Sample(I.X + FMath::Cos(A) * I.R * 0.7, I.Y + FMath::Sin(A) * I.R * 0.7) >= 40.0;
			}
			if (bSighted) Out.Places.Sight(Id);
		}
	}

	if (bCharcoal)
	{
		// Before chart_inked: his charcoal only, one pin of his own, no heat.
		Out.bInked = false;
		Out.InkedDay = -1;
		Out.Pins.Add(GHvitserkrShore.X, GHvitserkrShore.Y, Atlas::PinShape::Question, Atlas::PinInk::Ink, std::string());
		return;
	}

	Out.bInked = true;
	Out.InkedDay = FakeInkedDay;
	Out.bInkRevealPending = false;
	// A played saga has climbed a viewpoint or two: Varðey's (home waters) and Lundr's (8 km sketches).
	Atlas::RevealViewpoint(Out, 0.0, -5850.0);
	Atlas::RevealViewpoint(Out, 5625.0, 6750.0);
	for (const TCHAR* Isle : { TEXT("isle_vardey"), TEXT("isle_lundr") }) Out.Places.Discover(DragonBridge::ToStd(FString(Isle)), 2);
	// Pins: "nest?" on Mávastakkr (tracked), "camp" by Lundr's clearing, "fish" on Síldargrunn.
	const int32 Nest = Out.Pins.Add(GMavastakkr.X, GMavastakkr.Y, Atlas::PinShape::Stone, Atlas::PinInk::Woad, DragonBridge::ToStd(Preset(0)));
	Out.Pins.Add(GLundrCamp.X + 160.0, GLundrCamp.Y - 220.0, Atlas::PinShape::Cross, Atlas::PinInk::Madder, DragonBridge::ToStd(Preset(1)));
	Out.Pins.Add(GSildargrunn.X, GSildargrunn.Y, Atlas::PinShape::Wave, Atlas::PinInk::Ink, DragonBridge::ToStd(Preset(2)));
	Out.Tracked.Kind = Atlas::TrackKind::Pin;
	Out.Tracked.Id = std::to_string(Nest);
	Out.Tracked.X = GMavastakkr.X;
	Out.Tracked.Y = GMavastakkr.Y;
	Out.Tracked.SetAtS = T;
	// Heat at Lundr: three signs found round the clearing, and the camp scouted (held).
	Out.Heat.Add(GLundrCamp.X - 450.0, GLundrCamp.Y - 300.0, Atlas::HeatAmount::SignFound);
	Out.Heat.Add(GLundrCamp.X + 600.0, GLundrCamp.Y + 250.0, Atlas::HeatAmount::SignFound);
	Out.Heat.Add(GLundrCamp.X - 150.0, GLundrCamp.Y + 700.0, Atlas::HeatAmount::SignFound);
	Out.Heat.Hold("camp_lundr", GLundrCamp.X, GLundrCamp.Y, Atlas::HeatAmount::CampScouted);
	Out.Places.Discover("camp_lundr", 2);
}

void FDragonAtlasFake::ViewFor(EDragonAtlasScene Scene, EDragonChartStyle& OutStyle, FVector2D& OutCentreUV, float& OutZoom)
{
	const bool bEagle = Scene == EDragonAtlasScene::EagleZ1 || Scene == EDragonAtlasScene::EagleZ4;
	const bool bZ4 = Scene == EDragonAtlasScene::InkZ4 || Scene == EDragonAtlasScene::EagleZ4;
	OutStyle = bEagle ? EDragonChartStyle::Eagle : EDragonChartStyle::Ink;
	OutZoom = bZ4 ? 4.f : 1.f;
	// Zoom 4 sits over Varðvík (settlement labels, the cairn, Austrvarða, the track leaving it); the minimap's over the harbour mouth.
	OutCentreUV = bZ4 ? FDragonChartPainter::MToUV(FVector2D(-40.0, -1900.0), Atlas::WorldSizeM)
		: Scene == EDragonAtlasScene::Minimap ? FDragonChartPainter::MToUV(GHarbourMouth, Atlas::WorldSizeM)
		: FVector2D(0.5, 0.5);
}

void FDragonAtlasFake::Apply(UWorld* World, EDragonAtlasScene Scene)
{
	if (Scene == EDragonAtlasScene::None) return;
	FFakeState& S = State();
	UDragonAtlasSubsystem* AtlasSys = UDragonAtlasSubsystem::Get(World);
	if (!AtlasSys)
	{
		UE_LOG(LogDragon, Warning, TEXT("[Atlas] fake scene %s: no atlas subsystem; the chart shows the live state"), SceneName(Scene));
	}
	// The live atlas is saved once per run of shots (consecutive scenes replace only the fake).
	if (AtlasSys && !S.bSaved)
	{
		S.Saved = AtlasSys->GetData();
		S.bSaved = true;
	}

	Atlas::AtlasStateData Data;
	Build(Scene, Data);
	AddPlaces(World, Data, Scene == EDragonAtlasScene::Charcoal ? 1 : FakeInkedDay - 1);
	if (AtlasSys) AtlasSys->SetDataForShot(Data);

	S.Scene = Scene;
	ViewFor(Scene, S.Style, S.CentreUV, S.Zoom);

	if (Scene == EDragonAtlasScene::Minimap)
	{
		// FDragonUISettings::Get is a mutable static behind a const reference so shots can override in
		// memory without saving (as FDragonUIShots does); nothing here calls Save.
		FDragonUISettings& Mut = const_cast<FDragonUISettings&>(FDragonUISettings::Get());
		if (!S.bMinimapSaved)
		{
			S.bSavedMinimap = Mut.bMinimap;
			S.bMinimapSaved = true;
		}
		Mut.bMinimap = true;
	}

	const double Explored = (double)Data.Explored.CountAtLeast(128) / ((double)Atlas::ExploredRes * Atlas::ExploredRes) * 100.0;
	UE_LOG(LogDragon, Log, TEXT("[Atlas] fake scene %s: explored %.1f %% of the sheet, %d places, %d pins, %d trail points, inked %d"),
		SceneName(Scene), Explored, (int32)Data.Places.All().size(), (int32)Data.Pins.All().size(), (int32)Data.Breadcrumbs.Size(), Data.bInked ? 1 : 0);
}

void FDragonAtlasFake::Restore(UWorld* World)
{
	FFakeState& S = State();
	if (S.bSaved)
	{
		if (UDragonAtlasSubsystem* AtlasSys = UDragonAtlasSubsystem::Get(World)) AtlasSys->SetDataForShot(S.Saved);
		S.Saved = Atlas::AtlasStateData();
		S.bSaved = false;
	}
	if (S.bMinimapSaved)
	{
		const_cast<FDragonUISettings&>(FDragonUISettings::Get()).bMinimap = S.bSavedMinimap;
		S.bMinimapSaved = false;
	}
	if (S.Scene != EDragonAtlasScene::None) UE_LOG(LogDragon, Log, TEXT("[Atlas] fake scene %s restored to the live atlas"), SceneName(S.Scene));
	S.Scene = EDragonAtlasScene::None;
}
