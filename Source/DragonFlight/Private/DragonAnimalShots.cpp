#include "DragonAnimalShots.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonFlock.h"
#include "DragonForageSubsystem.h"
#include "DragonGrabComponent.h"
#include "DragonLair.h"
#include "DragonNeedsComponent.h"
#include "DragonPawn.h"
#include "DragonPlaces.h"
#include "DragonPlacesSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonFlockCore.h"
#include "Core/DragonLairCore.h"
#include "Core/DragonForageCore.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"

// The M4b gallery (DragonAnimalShots.h; Docs/Design/IMPL_M4.md §11.7).

namespace
{
	const TCHAR* const AnimalShotNames[] = { TEXT("fish_gannet_raft"), TEXT("lair_mavastakkr_cleft"), TEXT("perch_roof_listen"), TEXT("carry_creel"), TEXT("colony_startle"),
		TEXT("verbs_shake_drag"), TEXT("verbs_climb") };
	constexpr uint8 AnimalWeatherFair = 1;
	constexpr double M = 100.0;

	struct FAnimalShotState
	{
		FString Name;
		bool bPosed = false;
		bool bLogged = false;
		FVector Start = FVector::ZeroVector;
		float StartYaw = 0.f;
	};
	FAnimalShotState GAnimalShot;

	bool IsAnimalShot(const FString& Name)
	{
		for (const TCHAR* N : AnimalShotNames) if (Name == N) return true;
		return false;
	}

	ADragonPawn* AnimalShots_Pawn(UWorld* World)
	{
		APlayerController* PC = World ? World->GetFirstPlayerController() : nullptr;
		return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
	}

	struct FAnimalHeights final : public DragonCore::Lift::HeightQuery
	{
		const UDragonWorldSubsystem* W = nullptr;
		explicit FAnimalHeights(const UDragonWorldSubsystem* InW) : W(InW) {}
		double HeightAt(double X, double Y) const override { return W ? W->HeightAt(X * M, Y * M) / M : -100.0; }
	};

	FVector Yawed(float YawDeg, const FVector& Local) { return FRotator(0.f, YawDeg, 0.f).RotateVector(Local); }

	int32 AnimalShots_Sildargrunn(UDragonForageSubsystem* Fo)
	{
		if (!Fo) return -1;
		for (int32 i = 0; i < Fo->NumShoals(); ++i) if (Fo->GetShoalId(i) == FName(TEXT("shoal_sildargrunn"))) return i;
		return Fo->NumShoals() > 0 ? 0 : -1;
	}
}

bool DragonAnimalShots::IsRequested()
{
	FString Only;
	if (!FParse::Value(FCommandLine::Get(), TEXT("AutoShotOnly="), Only)) return false;
	TArray<FString> Keys;
	Only.ParseIntoArray(Keys, TEXT("+"));
	for (const FString& K : Keys)
		for (const TCHAR* N : AnimalShotNames)
			if (!K.IsEmpty() && FString(N).StartsWith(K)) return true;
	return false;
}

void DragonAnimalShots::Plan(UWorld* World, TArray<FDragonWorldShotSpec>& Out)
{
	const UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* W = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	const UDragonPlacesSubsystem* Places = UDragonPlacesSubsystem::Get(World);
	auto Ground = [W](double X, double Y) { return W ? FMath::Max(W->HeightAt(X * M, Y * M) / M, 0.0) : 0.0; };

	{
		// The signal: the raft over Síldargrunn on his right as he glides past (Hold re-poses him off the shoal as it is).
		FDragonWorldShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = TEXT("fish_gannet_raft");
		S.Hours = 7.5f;
		S.Weather = AnimalWeatherFair;
		S.SettleS = 4.f;
		S.bChase = true;
		S.bHideDragon = false;
		S.PoseM = FVector(9360.0, 10270.0, 35.0);
		S.PoseYawDeg = 0.f;
		S.PoseSpeed = 12.f;   // a silent glide: the raft lets him over it
		S.bSide = true;
		S.SideOffset = FVector(-1400.0, -700.0, 900.0);    // behind him, on his left, above
		S.SideAim = FVector(4500.0, 800.0, -4500.0);       // steeply down ahead: the raft wheeling and plunging under him
		S.SideFov = 62.f;
	}
	FVector LairO;
	float LairYaw = 0.f;
	if (ADragonLair::ResolveSite(World, FName(TEXT("lair_mavastakkr")), LairO, LairYaw))
	{
		// The cleft from its mouth, a little above: the bed, the walls round it, the shelf.
		const FVector O = LairO;
		const float Yaw = LairYaw;
		FDragonWorldShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = TEXT("lair_mavastakkr_cleft");
		S.Hours = 21.f;   // he lies down at 21:00 and sleeps to dawn: the shutter is at 05:30 light
		S.Weather = AnimalWeatherFair;
		S.SettleS = 7.f;
		S.bHideDragon = false;
		S.CamM = O + Yawed(Yaw, FVector(17.0, 6.5, 6.0));
		const FVector At = O + Yawed(Yaw, FVector(-5.5, 0.5, 1.0));
		S.CamRot = (At - S.CamM).Rotation();
		S.CamFov = 55.f;
	}
	else UE_LOG(LogDragon, Warning, TEXT("[AnimalShots] lair_mavastakkr_cleft: Mávastakkr's lair has no site: skipped"));
	if (const DragonCore::Places::Place* P = Places ? Places->GetIndex().FindPlace("perch_0601") : nullptr)
	{
		// Fjallskáli's ridge (Ch II beat 5): from 16 m off and 7 m above, slow, holding Land: the perch assist.
		const float Yaw = 225.f;
		const FVector Top(P->PosM.X, P->PosM.Y, P->PosM.Z);
		FDragonWorldShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = TEXT("perch_roof_listen");
		S.Hours = 18.f;
		S.Weather = AnimalWeatherFair;
		S.SettleS = 5.f;
		S.bChase = true;
		S.bHideDragon = false;
		S.PoseM = Top - Yawed(Yaw, FVector(16.0, 0.0, 0.0)) + FVector(0.0, 0.0, 7.0);
		S.PoseYawDeg = Yaw;
		S.PoseSpeed = 12.f;   // a silent glide (not the hover's downwash) when the assist takes him
		S.bSide = true;
		S.SideOffset = FVector(700.0, -2100.0, 80.0);     // on his left, level with the ridge: the roof and the wall under it
		S.SideAim = FVector(-200.0, 0.0, -150.0);
		S.SideFov = 55.f;
		S.bPanel = true;   // the HUD (the Listen line in the subtitles)
	}
	else UE_LOG(LogDragon, Warning, TEXT("[AnimalShots] perch_roof_listen: no perch_0601 (Fjallskáli's ridge) in Places.json: skipped"));
	{
		// The creel in his claws over the sea south of Varðvík's harbour, a gentle bank.
		const FVector Over(-400.0, -700.0, 0.0);
		FDragonWorldShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = TEXT("carry_creel");
		S.Hours = 15.f;
		S.Weather = AnimalWeatherFair;
		S.SettleS = 3.5f;
		S.bChase = true;
		S.bHideDragon = false;
		S.PoseM = Over + FVector(0.0, 0.0, Ground(Over.X, Over.Y) + 45.0);
		S.PoseYawDeg = 90.f;
		S.PoseSpeed = 26.f;
		S.bSide = true;
		S.SideOffset = FVector(600.0, 1700.0, 60.0);      // on his right, a little ahead, level with the creel's rim
		S.SideAim = FVector(80.0, 0.0, -60.0);
		S.SideFov = 50.f;
	}
	if (W)
	{
		// Mávastakkr's kittiwake colony (a 37 m face under the default lair's stack: the birds read at a lifting-off size,
		// where Fuglabjarg's 300 m wall dwarfs them). The flocks find the same cliff and ledges: FindSeaCliffs and NestsOnFace
		// are deterministic, the seed is the colony id's hash, and the count and spread are Species.json's (200 birds, +-45 m).
		const FDragonIsland* Isle = nullptr;
		for (const FDragonIsland& I : W->GetIslands()) if (I.Id == FName(TEXT("isle_mavastakkr"))) { Isle = &I; break; }
		std::vector<DragonCore::Flock::CliffSite> Sites;
		if (Isle)
		{
			const FAnimalHeights H(W);
			DragonCore::Flock::FindSeaCliffs(H, Isle->Centre.X / M, Isle->Centre.Y / M, Isle->Radius / M, 1, 400.0, 30.0, Sites);
		}
		if (!Sites.empty())
		{
			const DragonCore::Flock::CliffSite& C = Sites[0];
			const float A = (float)C.FaceYawDeg;
			FVector Out2 = Yawed(A, FVector(1.0, 0.0, 0.0)), Tan = Yawed(A, FVector(0.0, 1.0, 0.0));
			// The colony's ledges as ADragonFlocks lays them (the same seed: the id's hash; Species.json's 180 birds, +-70 m),
			// so the camera frames where the birds actually sit.
			const FAnimalHeights H(W);
			std::vector<DragonCore::Flock::Nest> Nests;
			DragonCore::Flock::NestsOnFace(H, C, 200, 45.0, DragonCore::Forage::Hash("colony_mavastakkr_1") | 1u, Nests);
			FVector Mid = DragonBridge::ToFVector(C.TopM);
			if (!Nests.empty())
			{
				Mid = FVector::ZeroVector;
				for (const DragonCore::Flock::Nest& N : Nests) Mid += DragonBridge::ToFVector(N.P);
				Mid /= (double)Nests.size();
			}
			// The camera: where the startled birds wheel (DragonCore::Flock::Colony's sea centre: out from the foot of the face
			// by 1.2 wheel radii, 84 m: the camera 55 m out, in the wheel's near side), at the ledges' height, looking back at
			// them; he races past between.
			const double OutM = DragonCore::Dist2D(C.TopM, C.FootM) + 55.0;
			const FVector Foot = DragonBridge::ToFVector(C.FootM);
			const FVector Wheel = Foot + Out2 * 55.0;   // inside the startled birds' wheel (84 m out, 70 m across)
			FDragonWorldShotSpec& S = Out.AddDefaulted_GetRef();
			S.Name = TEXT("colony_startle");
			S.Hours = 14.f;
			S.Weather = AnimalWeatherFair;
			S.SettleS = 1.9f;
			S.bHideDragon = false;
			// In among them: 24 m off the ledges at their height, looking along the face toward where he comes from, so the
			// wave runs at the camera: the far ledges already empty, the near ones still sitting at the shutter.
			S.CamM = Mid + Out2 * 42.0 + Tan * 30.0 + FVector(0.0, 0.0, 4.0);
			S.CamRot = (-Tan * 0.85 - Out2 * 1.0 + FVector(0.0, 0.0, 0.02)).Rotation();
			(void)Wheel;
			S.CamFov = 70.f;
			// Where Hold starts him: 50 m out from the ledges, a little above them, 170 m along the face, racing toward the colony.
			S.PoseM = Mid + Out2 * 18.0 - Tan * 120.0 + FVector(0.0, 0.0, 10.0);
			S.PoseYawDeg = (float)FMath::RadiansToDegrees(FMath::Atan2(Tan.Y, Tan.X));
			S.PoseSpeed = 45.f;
			UE_LOG(LogDragon, Display, TEXT("[AnimalShots] colony_startle: the face at (%.0f, %.0f) drop %.0f m looking %.0f deg; %d ledges round (%.0f, %.0f, %.0f); the camera %.0f m out"),
				C.TopM.X, C.TopM.Y, C.DropM, C.FaceYawDeg, (int32)Nests.size(), Mid.X, Mid.Y, Mid.Z, OutM);
		}
		else UE_LOG(LogDragon, Warning, TEXT("[AnimalShots] colony_startle: no sea cliff on Mávastakkr: skipped"));
	}
	PlanVerbs(World, Out);
}

namespace
{
	/** A beach like DragonNeedsShots' dry_sprawl one: 0.6..5 m above the sea, level within 1.6 m over 22 m, the sea within 50 m. */
	bool AnimalShots_Beach(const UDragonWorldSubsystem* W, double X, double Y, FVector& OutM, float& OutSeaYaw)
	{
		if (!W) return false;
		auto H = [W](double PX, double PY) { return W->HeightAt(PX * M, PY * M) / M; };
		for (double R = 0.0; R <= 8000.0; R += 25.0)
		{
			const int32 N = R <= 0.0 ? 1 : FMath::Max(8, FMath::RoundToInt(2.0 * PI * R / 25.0));
			for (int32 k = 0; k < N; ++k)
			{
				const double A = 2.0 * PI * k / N;
				const double PX = X + FMath::Cos(A) * R, PY = Y + FMath::Sin(A) * R, C = H(PX, PY);
				if (C < 0.6 || C > 5.0 || W->IsInLake(PX * M, PY * M, C * M)) continue;
				double Lo = C, Hi = C;
				for (int32 j = -1; j <= 1; ++j) for (int32 i = -1; i <= 1; ++i) { const double V = H(PX + i * 11.0, PY + j * 11.0); Lo = FMath::Min(Lo, V); Hi = FMath::Max(Hi, V); }
				if (Hi - Lo > 1.6) continue;
				for (int32 sIx = 0; sIx < 16; ++sIx)
				{
					const double B = 2.0 * PI * sIx / 16.0;
					if (H(PX + FMath::Cos(B) * 50.0, PY + FMath::Sin(B) * 50.0) < -0.5) { OutM = FVector(PX, PY, C); OutSeaYaw = (float)FMath::RadiansToDegrees(B); return true; }
				}
			}
		}
		return false;
	}

	/** Level ground (a 6 m disc within 0.8 m) with a climbable rise (slope 0.85..1.3 over the next 5..13 m) ahead of it. */
	bool AnimalShots_ClimbFoot(const UDragonWorldSubsystem* W, const UDragonPlacesSubsystem* Places, double X, double Y, FVector& OutM, float& OutYaw)
	{
		if (!W) return false;
		auto H = [W](double PX, double PY) { return W->HeightAt(PX * M, PY * M) / M; };
		for (double R = 0.0; R <= 1500.0; R += 10.0)
		{
			const int32 N = R <= 0.0 ? 1 : FMath::Max(8, FMath::RoundToInt(2.0 * PI * R / 10.0));
			for (int32 k = 0; k < N; ++k)
			{
				const double A = 2.0 * PI * k / N;
				const double PX = X + FMath::Cos(A) * R, PY = Y + FMath::Sin(A) * R, C = H(PX, PY);
				if (C < 2.0) continue;
				if (Places && Places->GetIndex().SettlementAt(PX, PY, 150.0)) continue;   // open country: no houses, no yards
				bool bLevel = true;
				for (int32 j = 0; j < 8 && bLevel; ++j) bLevel = FMath::Abs(H(PX + FMath::Cos(PI * j / 4.0) * 3.0, PY + FMath::Sin(PI * j / 4.0) * 3.0) - C) < 0.8;
				if (!bLevel) continue;
				for (int32 j = 0; j < 16; ++j)
				{
					const double B = 2.0 * PI * j / 16.0, Dx = FMath::Cos(B), Dy = FMath::Sin(B);
					const double S1 = (H(PX + Dx * 9.0, PY + Dy * 9.0) - H(PX + Dx * 5.0, PY + Dy * 5.0)) / 4.0;
					const double S2 = (H(PX + Dx * 13.0, PY + Dy * 13.0) - H(PX + Dx * 9.0, PY + Dy * 9.0)) / 4.0;
					if (S1 > 0.85 && S1 < 1.3 && S2 > 0.75 && S2 < 1.5) { OutM = FVector(PX, PY, C); OutYaw = (float)FMath::RadiansToDegrees(B); return true; }
				}
			}
		}
		return false;
	}
}

void DragonAnimalShots::PlanVerbs(UWorld* World, TArray<FDragonWorldShotSpec>& Out)
{
	const UGameInstance* GI = World ? World->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* W = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	FVector At;
	float Yaw = 0.f;
	if (AnimalShots_Beach(W, 4445.7, 1782.7, At, Yaw))
	{
		// Soaked on the beach nearest Kerlingin (Ch I): he sprawls, shakes the spray off, then lifts off: the wing-drag marks.
		FDragonWorldShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = TEXT("verbs_shake_drag");
		S.Hours = 13.f;
		S.Weather = AnimalWeatherFair;
		S.SettleS = 3.4f;   // mid-shake (it starts at 3.0 s); the lift-off follows at 4.6 s, after the shutter
		S.bChase = true;
		S.bHideDragon = false;
		S.PoseM = At;
		S.PoseYawDeg = Yaw + 90.f;
		S.bPoseGround = true;
		S.PoseSpeed = 0.f;
		S.bSide = true;
		S.SideOffset = FVector(900.0, -1500.0, 350.0);
		S.SideAim = FVector(0.0, 0.0, 150.0);
		S.SideFov = 50.f;
	}
	if (AnimalShots_ClimbFoot(W, UDragonPlacesSubsystem::Get(World), 1200.0, -3000.0, At, Yaw))
	{
		// Walking into a 40-50 degree rise on Varðey, away from the village: the scramble.
		FDragonWorldShotSpec& S = Out.AddDefaulted_GetRef();
		S.Name = TEXT("verbs_climb");
		S.Hours = 14.f;
		S.Weather = AnimalWeatherFair;
		S.SettleS = 4.5f;
		S.bChase = true;
		S.bHideDragon = false;
		S.PoseM = At;
		S.PoseYawDeg = Yaw;
		S.bPoseGround = true;
		S.PoseSpeed = 0.f;
		S.bSide = true;
		S.SideOffset = FVector(-600.0, -1600.0, 300.0);
		S.SideAim = FVector(300.0, 0.0, 200.0);
		S.SideFov = 55.f;
		UE_LOG(LogDragon, Display, TEXT("[AnimalShots] verbs_climb: the foot of a rise at (%.0f, %.0f, %.1f) facing %.0f"), At.X, At.Y, At.Z, Yaw);
	}
}

bool DragonAnimalShots::Stage(UWorld* World, const FDragonWorldShotSpec& Spec)
{
	if (!IsAnimalShot(Spec.Name)) return false;
	GAnimalShot = FAnimalShotState();
	GAnimalShot.Name = Spec.Name;
	ADragonPawn* Pawn = AnimalShots_Pawn(World);
	if (UDragonNeedsComponent* Needs = Pawn ? Pawn->GetNeeds() : nullptr) Needs->ResetForNewSaga();
	if (ADragonFlocks* F = ADragonFlocks::Get(World)) F->SetForceActive(Spec.Name == TEXT("fish_gannet_raft") || Spec.Name == TEXT("colony_startle"));
	if (Pawn && Pawn->GetPlaces()) Pawn->GetPlaces()->SetListenHurry(Spec.Name == TEXT("perch_roof_listen"));
	UE_LOG(LogDragon, Display, TEXT("[AnimalShots] stage %s"), *Spec.Name);
	return true;
}

bool DragonAnimalShots::Hold(UWorld* World, const FDragonWorldShotSpec& Spec, float SinceS)
{
	if (!IsAnimalShot(Spec.Name)) return false;
	ADragonPawn* Pawn = AnimalShots_Pawn(World);
	if (!Pawn) return true;
	ADragonPawn::FDragonScript& Sc = Pawn->EditScript();
	const bool bFirst = !GAnimalShot.bPosed;
	GAnimalShot.bPosed = true;
	if (Spec.Name == TEXT("fish_gannet_raft"))
	{
		if (bFirst)
		{
			UDragonForageSubsystem* Fo = UDragonForageSubsystem::Get(World);
			const int32 I = AnimalShots_Sildargrunn(Fo);
			if (I >= 0)
			{
				// 60 m west of the shoal's middle, 55 m up, gliding silently east over the gannets' wheel (12..34 m up).
				const FVector C = Fo->GetShoalPosM(I);
				Pawn->PhotoPose(FVector(C.X - 60.0, C.Y - 10.0, 55.0), 0.f);
				Pawn->PhotoSpeed(Spec.PoseSpeed);
				UE_LOG(LogDragon, Display, TEXT("[AnimalShots] fish_gannet_raft: %s at (%.0f, %.0f), he glides over it 55 m up"), *Fo->GetShoalId(I).ToString(), C.X, C.Y);
			}
		}
		Sc.Move = 0.f;
		Sc.Vertical = 0.f;
		if (!GAnimalShot.bLogged && SinceS > Spec.SettleS - 0.3f)
			if (const ADragonFlocks* F = ADragonFlocks::Get(World))
				for (int32 r = 0; r < F->NumRafts(); ++r)
					if (F->GetRaft(r).Shoal == FName(TEXT("shoal_sildargrunn")))
					{
						GAnimalShot.bLogged = true;
						const DragonCore::Flock::Raft& R = F->GetRaft(r).Sim;
						const DragonCore::Vec3 P0 = R.Agents().empty() ? DragonCore::Vec3() : R.Agents()[0].P;
						int32 Dg = 0, Dk = 0, Dh = 0;
						F->GetDrawn(Dg, Dk, Dh);
						UE_LOG(LogDragon, Display, TEXT("[AnimalShots] fish_gannet_raft: him at (%.0f, %.0f, %.0f), a gannet at (%.0f, %.0f, %.0f), raft shown %d; drawn: %d gannets, %d kittiwakes, %d herring; flocks %.2f ms"),
							Pawn->GetPosM().X, Pawn->GetPosM().Y, Pawn->GetPosM().Z, P0.X, P0.Y, P0.Z, F->GetRaft(r).bShown ? 1 : 0, Dg, Dk, Dh, F->GetLastTickMs());
						UE_LOG(LogDragon, Display, TEXT("[AnimalShots] instances:%s"), *F->DescribeInstances());
						UE_LOG(LogDragon, Display, TEXT("[AnimalShots] fish_gannet_raft at the shutter: %d gannets: wheel %d, dive %d, under %d, on the water %d, take-off %d, scattered %d; %d plunges so far"),
							(int32)R.Agents().size(), R.CountIn(DragonCore::Flock::Act::Wheel), R.CountIn(DragonCore::Flock::Act::Dive), R.CountIn(DragonCore::Flock::Act::Under),
							R.CountIn(DragonCore::Flock::Act::Sit), R.CountIn(DragonCore::Flock::Act::TakeOff), R.CountIn(DragonCore::Flock::Act::Scatter), R.GetDives());
					}
	}
	else if (Spec.Name == TEXT("lair_mavastakkr_cleft"))
	{
		if (bFirst)
		{
			ADragonLair* L = ADragonLair::Find(World, FName(TEXT("lair_mavastakkr")));
			if (L && L->IsBuilt())
			{
				// On the bed, under the lip (PhotoGround's trace from the sky would stand him on the overhang).
				Pawn->PhotoGround(L->GetBedM(), L->GetBedYawDeg());
				Pawn->TeleportToM(L->GetBedM() + FVector(0.0, 0.0, 0.05), false);
				L->SetShotHoard({ FName(TEXT("hoard_tarpot_lid")), FName(TEXT("hoard_footprint_cast")), FName(TEXT("hoard_egg_basket")) });
				L->Rest(true);
				Pawn->BeginSleep(-1.f);   // asleep through the shutter
			}
			else UE_LOG(LogDragon, Warning, TEXT("[AnimalShots] lair_mavastakkr_cleft: the lair is not built"));
		}
	}
	else if (Spec.Name == TEXT("perch_roof_listen"))
	{
		// Slow and close: hold Land, the assist flies him onto the ridge; then still, listening.
		Sc.Move = 0.f;
		Sc.Vertical = 0.f;
		Sc.bLand = !Pawn->IsPerched();
	}
	else if (Spec.Name == TEXT("carry_creel"))
	{
		if (bFirst)
		{
			TActorIterator<ADragonCreel> It(World);
			ADragonCreel* C = It ? *It : World->SpawnActor<ADragonCreel>();
			if (C && Pawn->GetGrab()) Pawn->GetGrab()->PickUp(C);
		}
		Sc.Move = 1.f;      // hold the speed PhotoSpeed set (no burst with a load)
		Sc.Turn = 0.12f;
		Sc.Vertical = 0.f;
	}
	else if (Spec.Name == TEXT("verbs_shake_drag"))
	{
		if (bFirst)
			if (UDragonNeedsComponent* Needs = Pawn->GetNeeds()) Needs->DebugSet(70.f, 100.f, 1.f, 0.f);
		Sc.Move = 0.f; Sc.WalkFwd = 0.f; Sc.WalkSide = 0.f;
		if (SinceS >= 3.0f && !GAnimalShot.bLogged) { GAnimalShot.bLogged = true; Pawn->ShakeSpray(); }
		if (SinceS >= 4.6f && Pawn->IsGrounded() && GAnimalShot.StartYaw == 0.f) { GAnimalShot.StartYaw = 1.f; Sc.bUpPressed = true; }
	}
	else if (Spec.Name == TEXT("verbs_climb"))
	{
		// Walk on into the rise (the script's walk is camera-relative: hold the camera behind him).
		Sc.WalkFwd = 1.f;
		Sc.WalkSide = 0.f;
		Sc.AimYaw = 0.f;
	}
	else if (Spec.Name == TEXT("colony_startle"))
	{
		if (bFirst)
		{
			Pawn->PhotoPose(Spec.PoseM, Spec.PoseYawDeg);
			Pawn->PhotoSpeed(Spec.PoseSpeed);
		}
		Sc.Move = 1.f;
		Sc.Vertical = 0.f;
		if (!GAnimalShot.bLogged && SinceS > Spec.SettleS - 0.3f)
			if (const ADragonFlocks* F = ADragonFlocks::Get(World))
			{
				double D = 0.0;
				const int32 I = F->NearestColony(Pawn->GetPosM(), &D);
				if (I >= 0)
				{
					GAnimalShot.bLogged = true;
					const DragonCore::Flock::Colony& Co = F->GetColony(I).Sim;
					UE_LOG(LogDragon, Display, TEXT("[AnimalShots] colony_startle at the shutter: %s %d birds: roosting %d, lifting %d, wheeling %d; the wave %.1f s old (%.0f m out)"),
						*F->GetColony(I).Id.ToString(), (int32)Co.Agents().size(), Co.CountIn(DragonCore::Flock::Act::Roost), Co.CountIn(DragonCore::Flock::Act::Launch),
						Co.CountIn(DragonCore::Flock::Act::Wheel), Co.GetStartleT(), Co.GetStartleT() * Co.GetSpecies().WaveMS);
				}
			}
	}
	return true;
}

void DragonAnimalShots::Finish(UWorld* World, const FDragonWorldShotSpec& Spec)
{
	if (!IsAnimalShot(Spec.Name)) return;
	ADragonPawn* Pawn = AnimalShots_Pawn(World);
	if (ADragonFlocks* F = ADragonFlocks::Get(World)) F->SetForceActive(false);
	if (Pawn)
	{
		Pawn->EndSleep();
		if (Pawn->GetPlaces()) Pawn->GetPlaces()->SetListenHurry(false);
		if (Pawn->GetGrab() && Pawn->GetGrab()->IsCarrying()) Pawn->GetGrab()->SetDown(TEXT("shot over"));
		if (UDragonNeedsComponent* Needs = Pawn->GetNeeds()) Needs->ResetForNewSaga();
	}
	if (ADragonLair* L = ADragonLair::Find(World, FName(TEXT("lair_mavastakkr")))) L->SetShotHoard({});
	UE_LOG(LogDragon, Display, TEXT("[AnimalShots] finish %s"), *Spec.Name);
	GAnimalShot = FAnimalShotState();
}
