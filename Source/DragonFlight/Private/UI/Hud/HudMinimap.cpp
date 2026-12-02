#include "UI/Hud/DragonHudMinimap.h"

#include "Core/DragonAtlasCore.h"
#include "DragonAtlasSubsystem.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntTypes.h"
#include "DragonMarkers.h"
#include "DragonPawn.h"
#include "DragonWorldSubsystem.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "HAL/PlatformTime.h"
#include "UI/Chart/DragonChartPainter.h"
#include "UI/DragonPainter.h"
#include "UI/DragonUISettings.h"
#include "UI/DragonUIStyle.h"
#include "UI/DragonUITune.h"

// The minimap (SYS_UI §8.7; IMPL_M3 §4.4): a heading-up disc cut from the active chart style by the
// same painter as the hub's chart. BuildMinimapView fills FUiHudFrame::Minimap on the game thread;
// FHudMinimap paints it top right and moves nothing else (the clock steps down by itself, §8 K2).

// Defined in DragonAtlasFake.cpp (P7): the ui_minimap shot's fixed pose (over Varðvík's harbour mouth).
namespace DragonAtlasFakeLink
{
	bool MinimapPose(FVector2D& OutCentreM, float& OutHeadingRad, float& OutAglM);
}

namespace
{
	namespace Atlas = DragonCore::Atlas;

	/** A distance shown in whole steps (10 m under 1 km, 100 m above), so the label changes rarely. */
	int32 DistanceKey(float Metres)
	{
		if (Metres < 0.f) return -1;
		return Metres < 1000.f ? FMath::RoundToInt(Metres / 10.f) : 100000 + FMath::RoundToInt(Metres / 100.f);
	}

	/** World metres -> the disc (heading-up), as FDragonChartPainter::PaintDisc turns it. */
	FVector2D DiscPoint(const FUiMinimapView& M, const FVector2D& PosM, const FVector2D& CentreLocal, float RadiusLocal)
	{
		const double Phi = -UE_DOUBLE_HALF_PI - (double)M.HeadingRad;
		const FVector2D D = PosM - M.CentreM;
		const double S = RadiusLocal / FMath::Max((double)M.RangeM, 1.0);
		return CentreLocal + FVector2D(D.X * FMath::Cos(Phi) - D.Y * FMath::Sin(Phi), D.X * FMath::Sin(Phi) + D.Y * FMath::Cos(Phi)) * S;
	}

	/** The gather is the costly part (strings, places): redone when the chart's sources change, he moved a third of the range, or a second passed (the trail). */
	struct FMinimapCache
	{
		uint32 Key = MAX_uint32;
		FVector2D GatheredAt = FVector2D::ZeroVector;
		float GatheredRange = 0.f;
		double GatheredTime = -1.0;
		TWeakObjectPtr<UWorld> World;
	};
}

void BuildMinimapView(UWorld* World, bool bSettingOn, float RealDt, FUiMinimapView& InOut)
{
	static FMinimapCache Cache;
	InOut.bOn = false;
	InOut.Hunters.Reset();
	InOut.bHasObjective = false;
	if (!bSettingOn || !World) return;

	// His pose: the ui_minimap shot's fixed one, else the pawn's.
	FVector2D PosM;
	float Heading = 0.f, AglM = 0.f, SpeedMS = 0.f;
	bool bGrounded = false;
	const bool bFake = DragonAtlasFakeLink::MinimapPose(PosM, Heading, AglM);
	if (!bFake)
	{
		const APlayerController* PC = World->GetFirstPlayerController();
		const ADragonPawn* Pawn = PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
		if (!Pawn) return;
		const FVector P = Pawn->GetPosM();
		PosM = FVector2D(P.X, P.Y);
		Heading = FMath::DegreesToRadians((float)Pawn->GetActorRotation().Yaw);
		SpeedMS = Pawn->GetSpeedMS();
		bGrounded = Pawn->IsGrounded();
		const UGameInstance* GI = World->GetGameInstance();
		const UDragonWorldSubsystem* WS = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
		// Over the sea the ground is the water, not the sea floor (HeightAt is negative there).
		AglM = WS ? FMath::Max(0.f, (float)(P.Z - FMath::Max(WS->HeightAt(P.X * 100.0, P.Y * 100.0), 0.0) / 100.0)) : (float)P.Z;
	}
	InOut.bOn = true;
	InOut.CentreM = PosM;
	InOut.HeadingRad = Heading;

	// The range law (SYS_UI §8.7), eased with a 0.6 s half-life; a shot or a first frame snaps.
	const float Target = FDragonChartPainter::MinimapRangeTargetM(SpeedMS, AglM, bGrounded);
	if (bFake || InOut.RangeM <= 1.f || Cache.World.Get() != World) InOut.RangeM = Target;
	else InOut.RangeM += (Target - InOut.RangeM) * (1.f - FMath::Pow(0.5f, FMath::Max(RealDt, 0.f) / 0.6f));

	// The chart's frame within reach (re-gathered only when it would differ).
	const UDragonAtlasSubsystem* AtlasSys = UDragonAtlasSubsystem::Get(World);
	const UDragonMarkerSubsystem* MS = UDragonMarkerSubsystem::Get(World);
	const EDragonChartStyle Style = FDragonUISettings::Get().ChartStyle == (uint8)EDragonChartStyle::Eagle ? EDragonChartStyle::Eagle : EDragonChartStyle::Ink;
	uint32 Key = HashCombine(GetTypeHash(AtlasSys ? AtlasSys->GetSerial() : 0u), GetTypeHash(MS ? MS->GetSerial() : 0u));
	Key = HashCombine(Key, GetTypeHash((uint32)Style));
	const double Now = FPlatformTime::Seconds();
	const bool bMoved = FVector2D::Distance(PosM, Cache.GatheredAt) > InOut.RangeM * 0.33 || FMath::Abs(InOut.RangeM - Cache.GatheredRange) > Cache.GatheredRange * 0.25f;
	if (Key != Cache.Key || bMoved || Cache.World.Get() != World || Now - Cache.GatheredTime > 1.0)
	{
		static const bool Layers[(int32)EDragonChartLayer::Count] = { true, true, true, true, true, false };
		// Copy a margin beyond the rim, so the disc stays full between gathers.
		FDragonChartPainter::Gather(World, Style, Layers, InOut.Chart, true, PosM, InOut.RangeM * 1.6f + 200.f);
		Cache.Key = Key;
		Cache.GatheredAt = PosM;
		Cache.GatheredRange = InOut.RangeM;
		Cache.GatheredTime = Now;
		Cache.World = World;
	}
	InOut.Chart.bHaveDragon = true;
	InOut.Chart.DragonUV = FDragonChartPainter::MToUV(PosM, InOut.Chart.TerrainSizeM);
	InOut.Chart.DragonYawRad = Heading;
	const bool bCharcoal = InOut.Chart.Sheet == EDragonChartSheet::Charcoal;

	// The rim pin: the tracked waypoint, else the story's objective (in charcoal only his own tracked pin).
	// (Under -UiFake, UDragonUISubsystem then lays the fake objective over it, relative to the disc's heading.)
	if (AtlasSys)
	{
		const Atlas::Track& T = AtlasSys->GetTrack();
		if (T.Kind != Atlas::TrackKind::None && (!bCharcoal || T.Kind == Atlas::TrackKind::Pin))
		{
			InOut.bHasObjective = true;
			InOut.ObjectiveM = FVector2D(T.X, T.Y);
		}
	}
	if (!InOut.bHasObjective && !bCharcoal && MS)
	{
		for (const FDragonMarker& M : MS->GetAll())
		{
			if (M.Kind != EDragonMarkerKind::Story || !M.bVisible) continue;
			InOut.bHasObjective = true;
			InOut.ObjectiveM = FVector2D(M.PosM.X, M.PosM.Y);
			break;
		}
	}
	InOut.ObjectiveDistanceM = InOut.bHasObjective ? (float)FVector2D::Distance(PosM, InOut.ObjectiveM) : 0.f;

	// Hood-men he can see, within range (never in a shot: the shot's pose is not where the pawn is).
	if (!bFake && !bCharcoal)
	{
		if (const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World))
		{
			TArray<FHuntMarkInfo> Marks;
			Hunt->GetAwarenessMarks(Marks, InOut.RangeM, 24);
			const TArray<FHuntPerson>& People = Hunt->GetPeople();
			for (const FHuntMarkInfo& Mk : Marks)
			{
				if (Mk.bDown) continue;
				FUiMinimapView::FHunter& H = InOut.Hunters.AddDefaulted_GetRef();
				H.PosM = FVector2D(Mk.HeadM.X, Mk.HeadM.Y);
				H.YawRad = People.IsValidIndex(Mk.Person) ? People[Mk.Person].YawRad : 0.f;
				// 2 alert (Ember), 1 suspicious or searching (Bronze), 0 calm (Ink).
				H.State = Mk.State == EHuntState::Alert ? 2
					: (Mk.State == EHuntState::Suspicious || Mk.State == EHuntState::Investigate || Mk.State == EHuntState::Search) ? 1 : 0;
			}
		}
	}
}

void FHudMinimap::Tick(const FHudCtx& Ctx)
{
	const FUiHudFrame& F = Ctx.F();
	const FUiMinimapView& M = F.Minimap;
	// Navigation: the compass's presence; never in a scene or in the cart.
	const bool bShow = M.bOn && !F.Cinema.bScene && !F.Hunt.bCaptive;
	const float Target = bShow ? Ctx.Alpha(EHudElement::Compass) : 0.f;
	const float Rate = Target > ShownAlpha ? 1.f / 0.18f : 1.f / 0.3f;
	ShownAlpha = Target > ShownAlpha ? FMath::Min(Target, ShownAlpha + Rate * Ctx.Dt) : FMath::Max(Target, ShownAlpha - Rate * Ctx.Dt);
	if (F.bFake) ShownAlpha = Target;   // a shot's frame is fixed, not mid-fade

	const int32 Key = (M.bOn && M.bHasObjective) ? DistanceKey(M.ObjectiveDistanceM) : -1;
	if (Key != LastObjectiveDist)
	{
		LastObjectiveDist = Key;
		ObjectiveDistStr = Key >= 0 ? FDragonUIFormat::Distance(M.ObjectiveDistanceM).ToString() : FString();
	}
}

void FHudMinimap::Paint(FDragonPainter& P, const FHudCtx& Ctx) const
{
	static FDragonTuned SizePx(TEXT("Minimap.Size"), 200.f);
	static FDragonTuned RightPx(TEXT("Minimap.Right"), 64.f);
	static FDragonTuned TopPx(TEXT("Minimap.Top"), 44.f);
	const FUiMinimapView& M = Ctx.F().Minimap;
	if (ShownAlpha <= 0.003f || !M.bOn) return;

	const float Size = FMath::Max(SizePx.Get(), 40.f);
	const float R = Size * 0.5f;
	// Hung from the top-right of the safe box (64/44 px at 100 %), like the clock it sits above.
	const float RightEdge = Ctx.FromRight(1920.f - RightPx.Get());
	const float TopEdge = Ctx.FromTop(TopPx.Get());
	const FVector2D C(RightEdge - R, TopEdge + R);

	P.PushAlpha(ShownAlpha);
	// A soft shadow lifts the disc off bright sky.
	P.SoftEllipse((float)C.X, (float)C.Y + 3.f, R + 10.f, R + 10.f, FDragonUIStyle::Color(EDragonColor::Night, 0.35f));
	P.NextLayer();
	FDragonChartPainter::PaintDisc(P, M.Chart, C, R, M.CentreM, M.RangeM, M.HeadingRad, Ctx.Now);

	// Hood-men: a dot and a facing tick, coloured by what they know.
	const bool bEagle = M.Chart.Sheet == EDragonChartSheet::Eagle;
	for (const FUiMinimapView::FHunter& H : M.Hunters)
	{
		const FVector2D L = DiscPoint(M, H.PosM, C, R);
		if (FVector2D::Distance(L, C) > R - 4.f) continue;
		const FLinearColor Col = H.State >= 2 ? FDragonUIStyle::Color(EDragonColor::Ember)
			: H.State == 1 ? FDragonUIStyle::Color(EDragonColor::Bronze)
			: FDragonUIStyle::Color(bEagle ? EDragonColor::Frost : EDragonColor::Ink);
		const FVector2D Face = DiscPoint(M, H.PosM + FVector2D(FMath::Cos(H.YawRad), FMath::Sin(H.YawRad)) * 40.0, C, R) - L;
		const FVector2D Dir = Face.GetSafeNormal();
		P.Disc((float)L.X, (float)L.Y, 3.f, Col, 8);
		P.Line((float)L.X, (float)L.Y, (float)(L.X + Dir.X * 7.0), (float)(L.Y + Dir.Y * 7.0), Col, 1.5f);
	}

	// The objective beyond the disc: an Ember chevron on the rim pointing at it, its distance OUTSIDE the
	// bezel (M3 round 2: "2.4 km" floated inside the disc with no glyph and read as a place name).
	if (M.bHasObjective)
	{
		const FVector2D L = DiscPoint(M, M.ObjectiveM, C, R);
		const FVector2D D = L - C;
		if (D.Size() > R - 9.f)
		{
			const FVector2D Dir = D.GetSafeNormal(), Nrm(-Dir.Y, Dir.X);
			const FVector2D Tip = C + Dir * (R + 7.f), Back = C + Dir * (R - 6.f);
			const FVector2D Tri[3] = { Tip, Back + Nrm * 7.f, Back - Nrm * 7.f };
			const FVector2D Halo[3] = { Tip + Dir * 1.5f, Back + Nrm * 9.f - Dir * 1.5f, Back - Nrm * 9.f - Dir * 1.5f };
			P.Tris(TArrayView<const FVector2D>(Halo, 3), FDragonUIStyle::Color(EDragonColor::Night, 0.6f));
			P.Tris(TArrayView<const FVector2D>(Tri, 3), FDragonUIStyle::Color(EDragonColor::Ember));
			if (!ObjectiveDistStr.IsEmpty())
			{
				const FVector2D At = C + Dir * (R + 26.f);
				P.SoftEllipse((float)At.X, (float)At.Y, 30.f, 14.f, FDragonUIStyle::Color(EDragonColor::Shadow, 0.45f));
				P.Digits(ObjectiveDistStr, (float)At.X, (float)At.Y - 8.f, EDragonType::Numeral, FDragonUIStyle::Color(EDragonColor::Ember), 0.5f, 14.f);
			}
		}
	}
	P.PopAlpha();
}
