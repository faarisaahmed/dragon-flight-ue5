#include "DragonNeedsShots.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonForageSubsystem.h"
#include "DragonNeedsComponent.h"
#include "DragonPawn.h"
#include "DragonSky.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonLiftCore.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

// The M4a gallery: fish_plunge, lift_ridge, dry_sprawl (DragonNeedsShots.h; Docs/Design/IMPL_M4.md §8).

namespace
{
	const TCHAR* const NeedsShotNames[] = { TEXT("fish_plunge"), TEXT("lift_ridge"), TEXT("dry_sprawl"), TEXT("dry_sprawl_hud") };
	constexpr uint8 NeedsWeatherFair = 1;   // EDragonWeather::Fair
	constexpr double M = 100.0;

	struct FNeedsShotState
	{
		FString Name;
		bool bPosed = false;
		bool bPlunged = false;
		float PlungedAt = -1.f;
	};
	FNeedsShotState GNeedsShot;

	bool IsNeedsShot(const FString& Name)
	{
		for (const TCHAR* N : NeedsShotNames) if (Name == N) return true;
		return false;
	}

	ADragonPawn* NeedsShots_Pawn(UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}

	struct FShotHeights final : public DragonCore::Lift::HeightQuery
	{
		const UDragonWorldSubsystem* W = nullptr;
		explicit FShotHeights(const UDragonWorldSubsystem* InW) : W(InW) {}
		double HeightAt(double X, double Y) const override { return W ? W->HeightAt(X * M, Y * M) / M : 0.0; }
	};

	/** The best windward slope on an island for a wind direction (unit, UE axes): where ridge lift 60 m up is strongest along 160 m of contour. */
	bool NeedsShots_FindRidge(const UDragonWorldSubsystem* W, FName IsleId, double WindX, double WindY, FVector& OutM, float& OutYawDeg, double& OutLift)
	{
		if (!W) return false;
		const FDragonIsland* Isle = nullptr;
		for (const FDragonIsland& I : W->GetIslands()) if (I.Id == IsleId) { Isle = &I; break; }
		if (!Isle) return false;
		const FShotHeights H(W);
		const DragonCore::Lift::Params P;
		// Along the contour, perpendicular to the wind: the slope rises on his left (downwind), the camera stands upwind (his right).
		// UE yaw psi: forward (cos, sin), right (-sin, cos). Right = -wind => psi = atan2(Wx, -Wy).
		const double Yaw = FMath::Atan2(WindX, -WindY);
		const double Fx = FMath::Cos(Yaw), Fy = FMath::Sin(Yaw);
		const double Cx = Isle->Centre.X / M, Cy = Isle->Centre.Y / M, R = Isle->Radius / M;
		double Best = 0.0;
		for (double Y = Cy - R; Y <= Cy + R; Y += 100.0)
			for (double X = Cx - R; X <= Cx + R; X += 100.0)
			{
				const double G = H.HeightAt(X, Y);
				if (G < 40.0) continue;
				double Score = 0.0;
				for (int32 k = -1; k <= 1; ++k)
				{
					const double PX = X + Fx * 80.0 * k, PY = Y + Fy * 80.0 * k;
					const double GZ = FMath::Max(H.HeightAt(PX, PY), 0.0);
					Score += DragonCore::Lift::RidgeLift(H, DragonCore::Vec3(PX, PY, GZ + 60.0), WindX * 6.0, WindY * 6.0, P);
				}
				if (Score > Best) { Best = Score; OutM = FVector(X, Y, G + 60.0); }
			}
		OutYawDeg = (float)FMath::RadiansToDegrees(Yaw);
		OutLift = Best / 3.0;
		return Best > 0.0;
	}

	/**
	 * The nearest beach to (X, Y): ground 0.6..5 m above the sea, level (a 3x3 of 11 m within 1.6 m), not a lake, the sea
	 * within 50 m. The archipelago is mostly cliff: a bake has ~50 such spots (Kerlingin's own foot is a cliff in this
	 * one; the nearest beach is ~3.4 km north-east, on Lundr's south shore).
	 */
	bool NeedsShots_FindShore(const UDragonWorldSubsystem* W, double X, double Y, FVector& OutM, float& OutSeaYawDeg)
	{
		if (!W) return false;
		auto H = [W](double PX, double PY) { return W->HeightAt(PX * M, PY * M) / M; };
		for (double R = 0.0; R <= 8000.0; R += 20.0)
		{
			const int32 N = R <= 0.0 ? 1 : FMath::Max(8, FMath::RoundToInt(2.0 * PI * R / 20.0));
			for (int32 k = 0; k < N; ++k)
			{
				const double A = 2.0 * PI * k / N;
				const double PX = X + FMath::Cos(A) * R, PY = Y + FMath::Sin(A) * R;
				const double C = H(PX, PY);
				if (C < 0.6 || C > 5.0 || W->IsInLake(PX * M, PY * M, C * M)) continue;
				double Lo = C, Hi = C;
				for (int32 j = -1; j <= 1; ++j)
					for (int32 i = -1; i <= 1; ++i)
					{
						const double V = H(PX + i * 11.0, PY + j * 11.0);
						Lo = FMath::Min(Lo, V);
						Hi = FMath::Max(Hi, V);
					}
				if (Hi - Lo > 1.6) continue;
				for (int32 s = 0; s < 16; ++s)
				{
					const double B = 2.0 * PI * s / 16.0;
					if (H(PX + FMath::Cos(B) * 50.0, PY + FMath::Sin(B) * 50.0) < -0.5)
					{
						OutM = FVector(PX, PY, C);
						OutSeaYawDeg = (float)FMath::RadiansToDegrees(B);
						return true;
					}
				}
			}
		}
		return false;
	}

	int32 NeedsShots_Sildargrunn(UDragonForageSubsystem* Fo)
	{
		if (!Fo) return -1;
		for (int32 i = 0; i < Fo->NumShoals(); ++i) if (Fo->GetShoalId(i) == FName(TEXT("shoal_sildargrunn"))) return i;
		return Fo->NumShoals() > 0 ? 0 : -1;
	}
}

bool DragonNeedsShots::IsRequested()
{
	FString Only;
	if (!FParse::Value(FCommandLine::Get(), TEXT("AutoShotOnly="), Only)) return false;
	TArray<FString> Keys;
	Only.ParseIntoArray(Keys, TEXT("+"));
	for (const FString& K : Keys)
		for (const TCHAR* N : NeedsShotNames)
			if (!K.IsEmpty() && FString(N).StartsWith(K)) return true;
	return false;
}

void DragonNeedsShots::Plan(UWorld* World, TArray<FDragonWorldShotSpec>& Out)
{
	const UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* W = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	const ADragonSky* Sky = ADragonSky::Get(World);

	{
		// Over Síldargrunn: Hold re-poses him over the shoal where it has wandered to when the shot starts.
		FDragonWorldShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = TEXT("fish_plunge");
		S.Hours = 13.f;
		S.Weather = NeedsWeatherFair;
		S.SettleS = 2.05f;   // (he is in the water at ~1.75 s on his clock: the spray still up)
		S.bChase = true;
		S.bHideDragon = false;
		S.PoseM = FVector(9360.0, 10440.0, 40.0);
		S.PoseYawDeg = 0.f;
		S.PoseSpeed = 22.f;
		S.bSide = true;
		S.SideOffset = FVector(-1400.0, 2600.0, 700.0);
		S.SideAim = FVector(200.0, 0.0, -150.0);
		S.SideFov = 55.f;
	}
	{
		// The best windward slope on Varðey for the prevailing wind.
		const float WindYaw = Sky ? Sky->WindYaw : 123.f;
		const double Wx = FMath::Cos(FMath::DegreesToRadians((double)WindYaw)), Wy = FMath::Sin(FMath::DegreesToRadians((double)WindYaw));
		FVector At;
		float Yaw = 0.f;
		double Lift = 0.0;
		if (NeedsShots_FindRidge(W, FName(TEXT("isle_vardey")), Wx, Wy, At, Yaw, Lift))
		{
			FDragonWorldShotSpec& S = Out.AddDefaulted_GetRef();
			S.Name = TEXT("lift_ridge");
			S.Hours = 16.f;
			S.Weather = NeedsWeatherFair;
			S.SettleS = 5.f;
			S.bChase = true;
			S.bHideDragon = false;
			S.PoseM = At;
			S.PoseYawDeg = Yaw;
			S.PoseSpeed = 35.f;
			S.bSide = true;
			// Upwind of him (his right), level with him, looking across him at the slope rising behind into the sky.
			S.SideOffset = FVector(-1800.0, 5200.0, -200.0);
			S.SideAim = FVector(700.0, 0.0, 600.0);
			S.SideFov = 65.f;
			UE_LOG(LogDragon, Display, TEXT("[NeedsShots] lift_ridge at (%.0f, %.0f, %.0f) m yaw %.0f, ridge lift %.2f m/s in a 6 m/s wind from yaw %.0f"),
				At.X, At.Y, At.Z, Yaw, Lift, WindYaw);
		}
		else UE_LOG(LogDragon, Warning, TEXT("[NeedsShots] lift_ridge: no windward slope found on isle_vardey: skipped"));
	}
	{
		// The beach at Kerlingin's foot (STORY_BIBLE Ch I: "he lands to dry on the beach at Kerlingin's foot").
		FVector At;
		float SeaYaw = 0.f;
		if (NeedsShots_FindShore(W, 4445.7, 1782.7, At, SeaYaw))
		{
			FDragonWorldShotSpec& S = Out.AddDefaulted_GetRef();
			S.Name = TEXT("dry_sprawl");
			S.Hours = 13.f;
			S.Weather = NeedsWeatherFair;
			S.SettleS = 7.f;
			S.bChase = true;
			S.bHideDragon = false;
			S.PoseM = At;
			S.PoseYawDeg = SeaYaw + 90.f;   // side-on to the sea, the camera on the land side looking out
			S.bPoseGround = true;
			S.PoseSpeed = 0.f;
			S.bSide = true;
			S.SideOffset = FVector(700.0, -1900.0, 650.0);
			S.SideAim = FVector(-100.0, 0.0, 120.0);
			S.SideFov = 55.f;
			UE_LOG(LogDragon, Display, TEXT("[NeedsShots] dry_sprawl on the shore at (%.0f, %.0f) h %.1f m, the sea at yaw %.0f"), At.X, At.Y, At.Z, SeaYaw);
			// The same with the HUD: the Wet and Fed glyphs (hungry), the Wind arc low, weary (the vignette, the bar).
			FDragonWorldShotSpec Hud = S;
			Hud.Name = TEXT("dry_sprawl_hud");
			Hud.bPanel = true;
			Hud.SettleS = 5.f;
			Out.Add(Hud);
		}
		else UE_LOG(LogDragon, Warning, TEXT("[NeedsShots] dry_sprawl: no beach within 8 km of Kerlingin: skipped"));
	}
}

bool DragonNeedsShots::Stage(UWorld* World, const FDragonWorldShotSpec& Spec)
{
	if (!IsNeedsShot(Spec.Name)) return false;
	GNeedsShot = FNeedsShotState();
	GNeedsShot.Name = Spec.Name;
	ADragonPawn* Pawn = NeedsShots_Pawn(World);
	UDragonNeedsComponent* Needs = Pawn ? Pawn->GetNeeds() : nullptr;
	if (Needs)
	{
		Needs->ResetForNewSaga();
		if (Spec.Name == TEXT("fish_plunge")) Needs->DebugSet(40.f, 100.f, 0.f, 0.f);
		else if (Spec.Name == TEXT("lift_ridge")) Needs->DebugSet(70.f, 50.f, 0.f, 0.f);
		else if (Spec.Name == TEXT("dry_sprawl")) Needs->DebugSet(70.f, 100.f, 1.f, 0.f);
		else if (Spec.Name == TEXT("dry_sprawl_hud")) Needs->DebugSet(28.f, 40.f, 1.f, 85.f);
	}
	UE_LOG(LogDragon, Display, TEXT("[NeedsShots] stage %s%s"), *Spec.Name, Needs ? TEXT("") : TEXT(" (no needs component)"));
	return true;
}

bool DragonNeedsShots::Hold(UWorld* World, const FDragonWorldShotSpec& Spec, float SinceS)
{
	if (!IsNeedsShot(Spec.Name)) return false;
	ADragonPawn* Pawn = NeedsShots_Pawn(World);
	if (!Pawn) return true;
	ADragonPawn::FDragonScript& Sc = Pawn->EditScript();
	if (Spec.Name == TEXT("fish_plunge"))
	{
		if (!GNeedsShot.bPosed)
		{
			// The shoal wanders (Síldargrunn: 150 m on a 15 min loop): start 30 m short of where it is now, 40 m up.
			GNeedsShot.bPosed = true;
			UDragonForageSubsystem* Fo = UDragonForageSubsystem::Get(World);
			const int32 I = NeedsShots_Sildargrunn(Fo);
			if (I >= 0)
			{
				const FVector Shoal = Fo->GetShoalPosM(I);
				const FVector Start = Shoal + FVector(0.0, -30.0, 40.0);
				Pawn->PhotoPose(Start, Spec.PoseYawDeg + 90.f);   // (yaw 90 = +Y: toward the shoal)
				Pawn->PhotoSpeed(Spec.PoseSpeed);
				UE_LOG(LogDragon, Display, TEXT("[NeedsShots] fish_plunge over %s at (%.0f, %.0f) m, t=%.2f"), *Fo->GetShoalId(I).ToString(), Shoal.X, Shoal.Y, SinceS);
			}
		}
		if (!GNeedsShot.bPlunged && Pawn->GetLocomotion() == EDragonLocomotion::Plunge)
		{
			GNeedsShot.bPlunged = true;
			GNeedsShot.PlungedAt = SinceS;
			UE_LOG(LogDragon, Display, TEXT("[NeedsShots] fish_plunge: in the water at t=%.2f (shutter at %.2f)"), SinceS, Spec.SettleS);
		}
		// Down hard until he is in, then a swoop back up.
		Sc.Move = 0.f;
		Sc.Vertical = GNeedsShot.bPlunged ? 0.6f : -1.f;
	}
	else if (Spec.Name == TEXT("dry_sprawl_hud"))
	{
		// Standing refills the Wind at 25/s: hold it at 40 so the arc is still up at the shutter.
		if (UDragonNeedsComponent* Needs = Pawn->GetNeeds()) Needs->DebugSet(-1.f, 40.f, -1.f, -1.f);
	}
	else if (Spec.Name == TEXT("lift_ridge"))
	{
		Sc.Move = 1.f;      // hold the cruise PhotoSpeed set
		Sc.Vertical = 0.f;
	}
	return true;
}

void DragonNeedsShots::Finish(UWorld* World, const FDragonWorldShotSpec& Spec)
{
	if (!IsNeedsShot(Spec.Name)) return;
	if (ADragonPawn* Pawn = NeedsShots_Pawn(World))
		if (UDragonNeedsComponent* Needs = Pawn->GetNeeds()) Needs->ResetForNewSaga();
	UE_LOG(LogDragon, Display, TEXT("[NeedsShots] finish %s%s"), *Spec.Name,
		Spec.Name == TEXT("fish_plunge") && !GNeedsShot.bPlunged ? TEXT(" (he never reached the water)") : TEXT(""));
	GNeedsShot = FNeedsShotState();
}
