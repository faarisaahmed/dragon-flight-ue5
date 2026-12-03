#include "DragonPhotoDirector.h"
#include "DragonDialogue.h"
#include "DragonHearths.h"
#include "DragonStoryRefs.h"
#include "DragonPlacesSubsystem.h"
#include "DragonSettlementDirector.h"
#include "UI/DragonUIShot.h"
#include "UI/DragonUISubsystem.h"
#include "HAL/IConsoleManager.h"
#include "DragonPawn.h"
#include "DragonNeedsComponent.h"
#include "DragonFlight.h"
#include "DragonGameMode.h"
#include "DragonSky.h"
#include "DragonWorldSubsystem.h"
#include "DragonScatter.h"
#include "DragonPlasma.h"
#include "DragonSceneDirector.h"
#include "DragonStoryDirector.h"
#include "Engine/Engine.h"
#include "HAL/PlatformTime.h"
#include "Dom/JsonObject.h"
#include "EngineUtils.h"
#include "LandscapeSubsystem.h"
#include "Camera/PlayerCameraManager.h"
#include "Camera/CameraActor.h"
#include "Engine/PointLight.h"
#include "Components/PointLightComponent.h"
#include "Camera/CameraComponent.h"
#include "Engine/GameInstance.h"
#include "GameFramework/GameUserSettings.h"
#include "HAL/FileManager.h"
#include "Kismet/GameplayStatics.h"
#include "Misc/CommandLine.h"
#include "Misc/Paths.h"
#include "UnrealClient.h"
#include "UnrealEngine.h"
#include "RenderUtils.h"
#include "Scalability.h"
#if WITH_EDITOR
#include "ShaderCompiler.h"
#include "TextureCompiler.h"
#include "StaticMeshCompiler.h"

#endif

namespace
{
	Scalability::FQualityLevels GPlayerLevels;
	bool bHavePlayerLevels = false;

	void RestorePlayerLevels()
	{
		if (!bHavePlayerLevels) return;
		Scalability::SetQualityLevels(GPlayerLevels, true);
		if (UGameUserSettings* S = GEngine ? GEngine->GetGameUserSettings() : nullptr) S->LoadSettings(true);
		bHavePlayerLevels = false;
	}
}

ADragonPhotoDirector::ADragonPhotoDirector()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.bTickEvenWhenPaused = true;
}

void ADragonPhotoDirector::EndPlay(const EEndPlayReason::Type Reason)
{
	RestorePlayerLevels();
	Super::EndPlay(Reason);
}

void ADragonPhotoDirector::BeginPlay()
{
	Super::BeginPlay();
	OutDir = FPaths::ProjectSavedDir() / TEXT("Screenshots/Auto");
	UE_LOG(LogDragon, Display, TEXT("[Photo] platform %s: Nanite %d (runtime %d), VSM %d, Lumen GI %d"),
		*LexToString(GMaxRHIShaderPlatform), UseNanite(GMaxRHIShaderPlatform), DoesRuntimeSupportNanite(GMaxRHIShaderPlatform, true, true),
		UseVirtualShadowMaps(GMaxRHIShaderPlatform, GMaxRHIFeatureLevel), DoesPlatformSupportLumenGI(GMaxRHIShaderPlatform));
	IFileManager::Get().MakeDirectory(*OutDir, true);
	// The engine's on-screen lines (Lumen's red "CachedLightingPreExposure" warning sat over the top of every
	// hunt chase frame, playtest round 2) are not part of the picture: off for the whole run, as the UI gallery does.
	if (GEngine) GEngine->bEnableOnScreenDebugMessagesDisplay = false;
	GAreScreenMessagesEnabled = false;

	int32 Quality = 3;
	FParse::Value(FCommandLine::Get(), TEXT("AutoShotQuality="), Quality);
	if (UGameUserSettings* S = GEngine ? GEngine->GetGameUserSettings() : nullptr)
	{
		// Not ApplySettings: that also saves, and a photo run must never change the player's own settings.
		// The engine also writes the live quality levels back to GameUserSettings.ini when it quits,
		// so remember the player's and put them back before exit.
		GPlayerLevels = Scalability::GetQualityLevels();
		bHavePlayerLevels = true;
		S->SetOverallScalabilityLevel(FMath::Clamp(Quality, 0, 4));
		S->ApplyNonResolutionSettings();
	}
	// -AutoShotCVars=r.A=1,r.B=2 : settings to try in the shots (Shipping ignores -ini: and the console).
	{
		FString CV;
		if (FParse::Value(FCommandLine::Get(), TEXT("AutoShotCVars="), CV, false))
		{
			TArray<FString> Pairs; CV.ParseIntoArray(Pairs, TEXT(","));
			for (const FString& Pr : Pairs)
			{
				FString K, V;
				if (Pr.Split(TEXT("="), &K, &V))
					if (IConsoleVariable* C = IConsoleManager::Get().FindConsoleVariable(*K)) { C->Set(*V, ECVF_SetByConsole); UE_LOG(LogDragon, Display, TEXT("[Photo] cvar %s=%s"), *K, *V); }
			}
		}
	}

	if (ADragonPlayerController* PC = Cast<ADragonPlayerController>(UGameplayStatics::GetPlayerController(this, 0)))
	{
		PC->bShowHud = false;
		PC->bShowHelp = false;
	}
	// Hold the dragon still while shaders compile, so it is still in the air for the chase shot.
	if (APawn* P = UGameplayStatics::GetPlayerPawn(this, 0)) P->CustomTimeDilation = 0.f;

	// Photos don't need a steady frame rate: let the vegetation fill in quickly.
	for (TActorIterator<ADragonScatter> It(GetWorld()); It; ++It) It->BudgetMs = 60.f;
	Camera = GetWorld()->SpawnActor<ACameraActor>();
	if (Camera)
	{
		Camera->GetCameraComponent()->SetFieldOfView(60.f);
		Camera->GetCameraComponent()->bConstrainAspectRatio = false;
	}
	PlanShots();
	// -AutoShotOnly=00+05 keeps only shots whose names start with those prefixes.
	FString Only;
	if (FParse::Value(FCommandLine::Get(), TEXT("AutoShotOnly="), Only))
	{
		TArray<FString> Keep; Only.ParseIntoArray(Keep, TEXT("+"));
		Shots.RemoveAll([&](const FShot& S) { for (const FString& K : Keep) if (S.Name.StartsWith(K)) return false; return true; });
	}
	FParse::Value(FCommandLine::Get(), TEXT("AutoShotTag="), Tag);
	UE_LOG(LogDragon, Display, TEXT("[Photo] %d shots planned -> %s"), Shots.Num(), *OutDir);
}

void ADragonPhotoDirector::PlanShots()
{
	Shots.Reset();
	// -AutoShotSpots=x:y:alt:bearing:hours[:speed|g]+... : the player's own view at the places in F8
	// reports (metres, compass bearing of the camera in degrees, time of day), hovering unless a
	// speed (m/s) is given. Shots 60_spot_0, 60_spot_1, ...
	FString Spots;
	if (FParse::Value(FCommandLine::Get(), TEXT("AutoShotSpots="), Spots))
	{
		TArray<FString> List; Spots.ParseIntoArray(List, TEXT("+"));
		for (int32 i = 0; i < List.Num(); ++i)
		{
			TArray<FString> F; List[i].ParseIntoArray(F, TEXT(":"));
			if (F.Num() < 4) continue;
			FShot Sp; Sp.Name = FString::Printf(TEXT("60_spot_%d"), i); Sp.bChase = true; Sp.bPose = true; Sp.bPanel = true;
			Sp.PoseM = FVector(FCString::Atod(*F[0]), FCString::Atod(*F[1]), FCString::Atod(*F[2]));
			Sp.PoseYaw = FCString::Atof(*F[3]) - 90.f;   // bearing (0 = north = -Y) -> UE yaw
			Sp.Hours = F.Num() > 4 ? FCString::Atof(*F[4]) : 15.5f;
			Sp.PoseSpeed = F.Num() > 5 ? FCString::Atof(*F[5]) : 0.f;
			Sp.Script.bOn = true; Sp.Script.Move = 0.f; Sp.SettleS = 4.f;
			if (F.Num() > 5 && F[5] == TEXT("g")) { Sp.bPoseGround = true; Sp.PoseSpeed = -1.f; Sp.Script = ADragonPawn::FDragonScript(); }   // standing there
			Shots.Add(Sp);
		}
	}
	FShot Chase; Chase.Name = TEXT("00_chase"); Chase.bChase = true; Chase.Hours = 15.5f;
	Shots.Add(Chase);
	FShot Close; Close.Name = TEXT("00b_dragon"); Close.bDragonClose = true; Close.Hours = 15.5f;
	Shots.Add(Close);

	const UDragonWorldSubsystem* W = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	if (!W) return;

	TArray<FDragonIsland> Isl = W->GetIslands();
	Isl.Sort([](const FDragonIsland& A, const FDragonIsland& B) { return A.Radius > B.Radius; });

	auto Look = [](const FVector& From, const FVector& To) { return (To - From).Rotation(); };
	const float Hours[] = { 15.5f, 19.4f, 11.0f, 17.5f, 6.2f, 14.0f };
	const int32 N = FMath::Min(Isl.Num(), 6);
	for (int32 i = 0; i < N; ++i)
	{
		const FDragonIsland& I = Isl[i];
		const double Ang = FMath::DegreesToRadians(200.0 + i * 67.0);
		const FVector Dir(FMath::Cos(Ang), FMath::Sin(Ang), 0.0);
		const double Top = FMath::Max(I.Centre.Z, 5000.0);

		// Aerial vista: the whole island, a dragon's-eye height.
		FShot A;
		A.Name = FString::Printf(TEXT("%02d_aerial_%s"), Shots.Num(), *I.Name.Replace(TEXT(" "), TEXT("")));
		A.Location = FVector(I.Centre.X, I.Centre.Y, 0.0) + Dir * I.Radius * 1.7 + FVector(0, 0, Top * 0.6 + 12000.0);
		A.Rotation = Look(A.Location, FVector(I.Centre.X, I.Centre.Y, Top * 0.35));
		A.Hours = Hours[i % UE_ARRAY_COUNT(Hours)];
		Shots.Add(A);

		// Low coast: just above the waves, looking up at the shore.
		if (i < 3)
		{
			FShot C;
			C.Name = FString::Printf(TEXT("%02d_coast_%s"), Shots.Num(), *I.Name.Replace(TEXT(" "), TEXT("")));
			C.Location = FVector(I.Centre.X, I.Centre.Y, 0.0) + Dir.RotateAngleAxis(25.0, FVector::UpVector) * I.Radius * 1.15 + FVector(0, 0, 2500.0);
			C.Rotation = Look(C.Location, FVector(I.Centre.X, I.Centre.Y, Top * 0.25));
			C.Hours = Hours[(i + 1) % UE_ARRAY_COUNT(Hours)];
			Shots.Add(C);
		}
	}

	// Home: the village bay from a hillside.
	const FVector Home = W->GetHome();
	FShot H;
	H.Name = FString::Printf(TEXT("%02d_home"), Shots.Num());
	H.Location = Home + FVector(-60000.0, -40000.0, 0.0);
	H.Location.Z = W->HeightAt(H.Location.X, H.Location.Y) + 15000.0;
	H.Rotation = Look(H.Location, Home);
	H.Hours = 16.5f;
	Shots.Add(H);
	// Ground: standing in the grass above the village, eye height, looking across the land.
	for (int32 k = 0; k < 48; ++k)
	{
		const double A = k * 0.7, R = 25000.0 + k * 6000.0;
		const FVector P = Home + FVector(FMath::Cos(A) * R, FMath::Sin(A) * R, 0.0);
		const double Z = W->HeightAt(P.X, P.Y);
		if (Z < 800.0 || Z > 15000.0) continue;
		// Gentle ground only: compare heights 20 m around.
		double Mx = Z, Mn = Z;
		for (int32 d = 0; d < 4; ++d)
		{
			const double Zd = W->HeightAt(P.X + (d == 0 ? 2000 : d == 1 ? -2000 : 0), P.Y + (d == 2 ? 2000 : d == 3 ? -2000 : 0));
			Mx = FMath::Max(Mx, Zd); Mn = FMath::Min(Mn, Zd);
		}
		if (Mx - Mn > 700.0) continue;
		FShot G;
		G.Name = TEXT("98_ground");
		G.Location = FVector(P.X, P.Y, Z + 170.0);
		FRotator Rt = Look(G.Location, FVector(Home.X, Home.Y, G.Location.Z));
		Rt.Pitch = -6.f;
		G.Rotation = Rt;
		G.Hours = 16.0f;
		Shots.Add(G);
		break;
	}
	// Village: the densest cluster of house plots, from a low hillside 150 m off.
	if (const TSharedPtr<FJsonObject> J = W->GetJson())
	{
		const TArray<TSharedPtr<FJsonValue>>* Plots = nullptr;
		if (J->TryGetArrayField(TEXT("village"), Plots) && Plots->Num() > 0)
		{
			TArray<FVector> Pts;
			for (const TSharedPtr<FJsonValue>& V : *Plots)
				if (const TSharedPtr<FJsonObject> P = V->AsObject())
					Pts.Add(FVector(P->GetNumberField(TEXT("x")) * 100.0, P->GetNumberField(TEXT("z")) * 100.0, P->GetNumberField(TEXT("h")) * 100.0));
			int32 BestI = 0, BestN = -1;
			for (int32 i = 0; i < Pts.Num(); i += 3)
			{
				int32 Near = 0;
				for (const FVector& Q : Pts) Near += FVector::Dist2D(Q, Pts[i]) < 15000.0;
				if (Near > BestN) { BestN = Near; BestI = i; }
			}
			const FVector C = Pts[BestI];
			for (int32 k = 0; k < 8; ++k)
			{
				const double A = k * PI / 4.0;
				FVector L = C + FVector(FMath::Cos(A), FMath::Sin(A), 0.0) * 15000.0;
				const double G = W->HeightAt(L.X, L.Y);
				if (G < 0.0) continue;
				L.Z = FMath::Max(G, C.Z) + 4500.0;
				FShot Vg; Vg.Name = TEXT("96_village"); Vg.Location = L; Vg.Rotation = Look(L, C); Vg.Hours = 15.0f;
				Shots.Add(Vg);
				break;
			}
		}
	}
	// River: the longest one, from above its middle reach, looking downstream.
	{
		const FDragonRiver* Best = nullptr;
		for (const FDragonRiver& R : W->GetRivers()) if (!Best || R.Points.Num() > Best->Points.Num()) Best = &R;
		if (Best && Best->Points.Num() > 6)
		{
			const int32 Mid = Best->Points.Num() / 3;
			const FVector A = Best->Points[Mid], B = Best->Points[FMath::Min(Mid + 4, Best->Points.Num() - 1)];
			FVector Dir = B - A; Dir.Z = 0; Dir.Normalize();
			FShot Rv;
			Rv.Name = TEXT("97_river");
			Rv.Location = A - Dir * 8000.0 + FVector(0, 0, 0);
			Rv.Location.Z = FMath::Max(W->HeightAt(Rv.Location.X, Rv.Location.Y), A.Z) + 6000.0;
			Rv.Rotation = Look(Rv.Location, B);
			Rv.Hours = 14.5f;
			Shots.Add(Rv);
		}
	}
	// Lakes: the biggest, from its shore 40 m up; and the dragon coming down on it (he should swim).
	{
		const FDragonLake* Big = nullptr; int32 BigN = 0;
		for (const FDragonLake& L : W->GetLakes())
		{
			int32 NW = 0; for (uint8 B : L.Wet) NW += B;
			if (NW > BigN) { BigN = NW; Big = &L; }
		}
		if (Big)
		{
			FVector2D C(0, 0); int32 NC = 0;
			for (int32 y = 0; y < Big->H; ++y) for (int32 x = 0; x < Big->W; ++x)
				if (Big->Wet[y * Big->W + x]) { C += FVector2D(Big->Bounds.Min.X + (x + 0.5) * Big->Cell, Big->Bounds.Min.Y + (y + 0.5) * Big->Cell); ++NC; }
			C /= FMath::Max(NC, 1);
			const double Rad = FMath::Sqrt(NC * Big->Cell * Big->Cell / PI);
			FShot Lk; Lk.Name = TEXT("47_lake"); Lk.Hours = 15.f;
			Lk.Location = FVector(C.X + Rad * 1.3, C.Y + Rad * 0.6, Big->Level + 4000.0);
			Lk.Location.Z = FMath::Max(Lk.Location.Z, W->HeightAt(Lk.Location.X, Lk.Location.Y) + 3000.0);
			Lk.Rotation = Look(Lk.Location, FVector(C.X, C.Y, Big->Level));
			Shots.Add(Lk);
			FShot Ll; Ll.Name = TEXT("47b_lake_land"); Ll.bChase = true; Ll.bPose = true; Ll.Hours = 15.f;
			// over its deepest water
			FVector2D Deep = C; double DeepZ = 1e12;
			for (int32 y = 0; y < Big->H; ++y) for (int32 x = 0; x < Big->W; ++x)
				if (Big->Wet[y * Big->W + x])
				{
					const FVector2D P(Big->Bounds.Min.X + (x + 0.5) * Big->Cell, Big->Bounds.Min.Y + (y + 0.5) * Big->Cell);
					const double Z = W->HeightAt(P.X, P.Y);
					if (Z < DeepZ) { DeepZ = Z; Deep = P; }
				}
			Ll.PoseM = FVector(Deep.X, Deep.Y, Big->Level + 600.0) / 100.0; Ll.PoseYaw = 30.f; Ll.PoseSpeed = 0.f;
			Ll.Script.bOn = true; Ll.Script.bLand = true; Ll.SettleS = 8.f;
			Shots.Add(Ll);
		}
	}
	// Plasma: a bolt bursting on a hillside above the home bay (late afternoon and dusk), and
	// one in flight, from about where the chase camera would be.
	{
		FVector T = Home + FVector(-30000.0, -22000.0, 0.0);
		T.Z = W->HeightAt(T.X, T.Y);
		if (T.Z < 300.0) { T = Home; T.Z = W->HeightAt(T.X, T.Y); }
		const FVector In = FVector(-16000.0, 14000.0, 11000.0).GetSafeNormal();     // toward where the bolt comes from
		const FVector Side = FVector::CrossProduct(In, FVector::UpVector).GetSafeNormal();
		FShot Pb; Pb.Name = TEXT("20_plasma_blast"); Pb.bPlasma = true; Pb.Target = T; Pb.PlasmaLead = 0.22f;
		Pb.Location = T + In * 8000.0 + Side * 2500.0 + FVector(0, 0, 600.0);
		Pb.Rotation = Look(Pb.Location, T + FVector(0, 0, 500.0)); Pb.Hours = 17.5f;
		Shots.Add(Pb);
		FShot Pl = Pb; Pl.Name = TEXT("20a_plasma_late"); Pl.PlasmaLead = 0.9f;   // fire and smoke a second on
		Shots.Add(Pl);
		FShot Pd = Pb; Pd.Name = TEXT("20b_plasma_dusk"); Pd.Hours = 21.6f; Pd.PlasmaLead = 0.12f;
		Shots.Add(Pd);
		// In flight: the camera beside the path, 60 m short of where the bolt is at the shutter.
		FShot Pf = Pb; Pf.Name = TEXT("20c_plasma_flight"); Pf.PlasmaLead = -0.18f; Pf.Hours = 16.f;
		const FVector AtShutter = T + In * 24000.0 * (0.18f / 0.4f);
		Pf.Location = AtShutter + In * 4500.0 + Side * 1800.0 + FVector(0, 0, 400.0);
		Pf.Rotation = Look(Pf.Location, AtShutter);
		Shots.Add(Pf);
	}
	// The cold north: the two most arctic islands of size.
	{
		TArray<FDragonIsland> Cold = W->GetIslands();
		Cold.Sort([W](const FDragonIsland& A, const FDragonIsland& B) { return W->ColdAt(A.Centre.X, A.Centre.Y) > W->ColdAt(B.Centre.X, B.Centre.Y); });
		for (int32 i = 0; i < FMath::Min(2, Cold.Num()); ++i)
		{
			const FDragonIsland& I = Cold[i];
			FShot A; A.Name = FString::Printf(TEXT("21_arctic_%s"), *I.Name.Replace(TEXT(" "), TEXT("")));
			const FVector Dir(FMath::Cos(2.2 + i), FMath::Sin(2.2 + i), 0.0);
			A.Location = FVector(I.Centre.X, I.Centre.Y, 0.0) + Dir * I.Radius * 1.6 + FVector(0, 0, 32000.0);
			A.Rotation = Look(A.Location, FVector(I.Centre.X, I.Centre.Y, 8000.0)); A.Hours = 14.f;
			Shots.Add(A);
		}
	}
	// One island of each character (World.json "biomes"): volcanic, woodland, moorland.
	if (const TSharedPtr<FJsonObject> J = W->GetJson())
	{
		const TSharedPtr<FJsonObject>* Bio = nullptr;
		if (J->TryGetObjectField(TEXT("biomes"), Bio))
		{
			TSet<FString> Done;
			for (const FDragonIsland& I : W->GetIslands())
			{
				FString B;
				if (!(*Bio)->TryGetStringField(I.Name, B) || Done.Contains(B)) continue;
				Done.Add(B);
				FShot A; A.Name = FString::Printf(TEXT("24_%s_%s"), *B, *I.Name.Replace(TEXT(" "), TEXT("")).Replace(TEXT("'"), TEXT("")));
				const FVector Dir(FMath::Cos(0.8 + Done.Num()), FMath::Sin(0.8 + Done.Num()), 0.0);
				A.Location = FVector(I.Centre.X, I.Centre.Y, 0.0) + Dir * I.Radius * 1.25 + FVector(0, 0, 0);
				A.Location.Z = FMath::Max(0.0, W->HeightAt(A.Location.X, A.Location.Y)) + 26000.0;
				A.Rotation = Look(A.Location, FVector(I.Centre.X, I.Centre.Y, 6000.0)); A.Hours = 14.5f;
				Shots.Add(A);
			}
		}
	}
	// Showcase: the player's view flying in on one island of each kind (home, volcanic, woodland,
	// moorland, the arctic), and the dragon firing at a sea cliff, in the light that suits each.
	{
		TArray<const FDragonIsland*> Pick;
		TArray<FString> Kind;
		auto AddIsle = [&](const FDragonIsland* I, const FString& K) { if (I && !Pick.Contains(I)) { Pick.Add(I); Kind.Add(K); } };
		const FDragonIsland* HomeIsle = nullptr;
		for (const FDragonIsland& I : W->GetIslands())
			if (!HomeIsle || FVector::Dist2D(I.Centre, Home) < FVector::Dist2D(HomeIsle->Centre, Home)) HomeIsle = &I;
		AddIsle(HomeIsle, TEXT("home"));
		if (const TSharedPtr<FJsonObject> J = W->GetJson())
		{
			const TSharedPtr<FJsonObject>* Bio = nullptr;
			if (J->TryGetObjectField(TEXT("biomes"), Bio))
			{
				TSet<FString> Done;
				for (const FDragonIsland& I : W->GetIslands())
				{
					FString B;
					if ((*Bio)->TryGetStringField(I.Name, B) && !Done.Contains(B) && I.Radius > 60000.0) { Done.Add(B); AddIsle(&I, B); }
				}
			}
		}
		{
			const FDragonIsland* Cold = nullptr;
			for (const FDragonIsland& I : W->GetIslands())
				if (I.Radius > 60000.0 && (!Cold || W->ColdAt(I.Centre.X, I.Centre.Y) > W->ColdAt(Cold->Centre.X, Cold->Centre.Y))) Cold = &I;
			AddIsle(Cold, TEXT("arctic"));
		}
		const float Light[] = { 17.5f, 19.8f, 15.0f, 18.5f, 14.0f, 16.5f };
		for (int32 k = 0; k < Pick.Num(); ++k)
		{
			const FDragonIsland& I = *Pick[k];
			const FString Nm = I.Name.Replace(TEXT(" "), TEXT("")).Replace(TEXT("'"), TEXT(""));
			// Of 16 bearings, the one whose approach is the widest open water (no fjords), then walk
			// out from the centre to the coast along it.
			auto CoastAlong = [&](const FVector& Dir)
			{
				FVector C = FVector(I.Centre.X, I.Centre.Y, 0.0);
				for (double r = 0.0; r < I.Radius * 3.0; r += 1000.0)
				{
					C = FVector(I.Centre.X, I.Centre.Y, 0.0) + Dir * r;
					if (r > I.Radius * 0.3 && W->HeightAt(C.X, C.Y) < -200.0) break;
				}
				return C;
			};
			FVector D(1, 0, 0); double BestScore = -1e9;
			for (int32 a = 0; a < 16; ++a)
			{
				const double Ang = 0.3 * k + a * UE_DOUBLE_TWO_PI / 16.0;
				const FVector Dir(FMath::Cos(Ang), FMath::Sin(Ang), 0.0);
				const FVector Side(-Dir.Y, Dir.X, 0.0);
				const FVector C = CoastAlong(Dir);
				double Score = 0.0;
				for (double Out = 5000.0; Out <= 60000.0; Out += 5000.0)
					for (double Sd = -40000.0; Sd <= 40000.0; Sd += 10000.0)
					{
						const FVector Q = C + Dir * Out + Side * Sd;
						Score += W->HeightAt(Q.X, Q.Y) < -500.0 ? 1.0 : 0.0;
					}
				// and something worth looking at: high ground just inland
				const FVector In = C - Dir * 20000.0;
				Score += FMath::Clamp(W->HeightAt(In.X, In.Y) / 2000.0, 0.0, 15.0);
				if (Score > BestScore) { BestScore = Score; D = Dir; }
			}
			const FVector Coast = CoastAlong(D);
			// Flying in, angled 18 degrees off the centre line so the coast runs across the view.
			FShot Fl; Fl.Name = FString::Printf(TEXT("30_fly_%s_%s"), *Kind[k], *Nm); Fl.bChase = true; Fl.bPose = true;
			Fl.Hours = Light[k % 6];
			const FVector Start = Coast + D * 90000.0;
			Fl.PoseM = FVector(Start.X, Start.Y, 13000.0) / 100.0;
			Fl.PoseYaw = (-D).Rotation().Yaw + 18.f;
			Shots.Add(Fl);
			// Firing at the cliffs: nearer in, the bolt bursting on the first high ground ahead.
			FShot Fi = Fl; Fi.Name = FString::Printf(TEXT("31_fire_%s_%s"), *Kind[k], *Nm); Fi.bDragonFires = true; Fi.PlasmaLead = 0.15f;
			const FVector Near = Coast + D * 30000.0;
			Fi.PoseM = FVector(Near.X, Near.Y, 7000.0) / 100.0;
			Fi.PoseYaw = (-D).Rotation().Yaw;
			FVector T = Coast;
			for (double r = 0.0; r < I.Radius; r += 1000.0)
			{
				T = Coast - D * r;
				if (W->HeightAt(T.X, T.Y) > 1500.0) break;
			}
			T.Z = W->HeightAt(T.X, T.Y) + 800.0;
			Fi.Target = T;
			Shots.Add(Fi);
			// Low over the island itself: turf, rocks, shrubs and trees from the player's height.
			{
				FShot Ov = Fl; Ov.Name = FString::Printf(TEXT("32_over_%s_%s"), *Kind[k], *Nm);
				const FVector In = Coast - D * 45000.0;
				Ov.PoseM = FVector(In.X, In.Y, FMath::Max(0.0, W->HeightAt(In.X, In.Y)) + 4500.0) / 100.0;
				Ov.PoseYaw = (-D).Rotation().Yaw + 35.f;
				Shots.Add(Ov);
			}
			if (k == 0)
			{
				// Mechanics, scripted: skimming the sea, hovering over it, landing, walking, swimming.
				const FVector Sea = Coast + D * 60000.0;                  // 600 m out: open water
				const float Along = (-D).Rotation().Yaw + 90.f;            // parallel to the coast
				FShot Sk = Fl; Sk.Name = TEXT("40_skim_knife"); Sk.PoseM = FVector(Sea.X, Sea.Y, 900.0) / 100.0; Sk.PoseYaw = Along;
				Sk.PoseSpeed = 34.f; Sk.Script.bOn = true; Sk.Script.Move = 1.f; Sk.Script.Vertical = -0.45f; Sk.Script.Knife = 1; Sk.SettleS = 2.0f; Sk.Hours = 16.5f;
				Shots.Add(Sk);
				FShot Sb = Sk; Sb.Name = TEXT("40b_skim_feet"); Sb.Script.Knife = 0; Sb.Script.Vertical = -0.5f; Sb.PoseM.Z = 3.0; Sb.SettleS = 3.f;
				Shots.Add(Sb);
				FShot Hv = Sk; Hv.Name = TEXT("41_hover_water"); Hv.PoseM.Z = 4.0; Hv.PoseSpeed = 0.f; Hv.Script.Move = 0.f; Hv.Script.Knife = 0; Hv.Script.Vertical = 0.f; Hv.SettleS = 4.5f;
				Shots.Add(Hv);
				// The shore up close from just off it: the surf and the foam along the waterline.
				{
					FShot Sh = Hv; Sh.Name = TEXT("41b_shore_low");
					const FVector Off = Coast + D * 7000.0;
					Sh.PoseM = FVector(Off.X, Off.Y, 1800.0) / 100.0; Sh.PoseYaw = (-D).Rotation().Yaw + 25.f; Sh.SettleS = 4.f;
					Shots.Add(Sh);
				}
				// Aiming from a hover 30 m over the sea: level, steeply down (the bolt into the water)
				// and steeply up, with the HUD's crosshair, the bolt in the air at the shutter.
				{
					FShot Am = Hv; Am.bPanel = true; Am.PoseM.Z = 30.0; Am.SettleS = 3.25f;
					Am.Script.bAim = true; Am.Script.FireAt = 3.1f;
					Am.Name = TEXT("53_aim_level"); Am.Script.AimPitch = 0.2f; Shots.Add(Am);
					Am.Name = TEXT("53_aim_down"); Am.Script.AimPitch = 1.15f; Shots.Add(Am);
					Am.Name = TEXT("53_aim_up"); Am.Script.AimPitch = -0.95f; Shots.Add(Am);
					// and the water's answer, half a second and a second and a half after the bolt goes in
					Am.Name = TEXT("53b_water_hit_0"); Am.Script.AimPitch = 1.15f; Am.SettleS = 3.65f; Am.bPanel = false; Shots.Add(Am);
					Am.Name = TEXT("53b_water_hit_1"); Am.SettleS = 4.6f; Shots.Add(Am);
					// skimming: aimed a few degrees down, the bolt runs low over the water
					Am.Name = TEXT("53c_skim_bolt"); Am.Script.AimPitch = 0.42f; Am.PoseM.Z = 6.0; Am.SettleS = 3.4f; Shots.Add(Am);
				}
				// A gentle patch of turf inland for the landing and the walk.
				FVector Turf = Coast - D * 45000.0;
				for (int32 Ring = 0; Ring < 30; ++Ring)
				{
					bool bOk = false;
					for (int32 a = 0; a < 12 && !bOk; ++a)
					{
						const FVector Q = Coast - D * 45000.0 + FVector(FMath::Cos(a * 0.5236), FMath::Sin(a * 0.5236), 0.0) * (Ring * 4000.0);
						const double G0 = W->HeightAt(Q.X, Q.Y);
						const double Gx = W->HeightAt(Q.X + 1500.0, Q.Y), Gy = W->HeightAt(Q.X, Q.Y + 1500.0), Gx2 = W->HeightAt(Q.X - 1500.0, Q.Y);
						if (G0 > 800.0 && FMath::Abs(Gx - G0) < 250.0 && FMath::Abs(Gy - G0) < 250.0 && FMath::Abs(Gx2 - G0) < 250.0) { Turf = Q; bOk = true; }
					}
					if (bOk) break;
				}
				const double TurfZ = W->HeightAt(Turf.X, Turf.Y) / 100.0;
				FShot La = Fl; La.Name = TEXT("42a_land_flare"); La.PoseM = FVector(Turf.X / 100.0, Turf.Y / 100.0, TurfZ + 16.0); La.PoseYaw = (-D).Rotation().Yaw + 35.f;
				La.PoseSpeed = 12.f; La.Script.bOn = true; La.Script.bLand = true; La.SettleS = 1.6f; La.Hours = 15.5f;
				Shots.Add(La);
				FShot Lb = La; Lb.Name = TEXT("42b_land_touch"); Lb.SettleS = 3.4f; Shots.Add(Lb);
				FShot Lc = La; Lc.Name = TEXT("42c_land_settled"); Lc.SettleS = 6.f; Shots.Add(Lc);
				FShot Wa = La; Wa.Name = TEXT("43_walk"); Wa.bPoseGround = true; Wa.PoseM.Z = TurfZ; Wa.Script = ADragonPawn::FDragonScript(); Wa.Script.bOn = true; Wa.Script.WalkFwd = 1.f; Wa.SettleS = 4.f;
				Shots.Add(Wa);
				FShot Ga = Wa; Ga.Name = TEXT("43b_gallop"); Ga.Script.bSprint = true; Ga.SettleS = 5.f; Shots.Add(Ga);
				// Rig tests, seen from the side: standing, a walk cycle in four moments, a gallop.
				{
					FShot Sd = Wa; Sd.bSide = true;
					Sd.Name = TEXT("51_side_stand"); Sd.Script.WalkFwd = 0.f; Sd.SettleS = 4.f; Shots.Add(Sd);
					const TCHAR* Ph[] = { TEXT("a"), TEXT("b"), TEXT("c"), TEXT("d") };
					for (int32 i = 0; i < 4; ++i)
					{
						FShot Wk = Sd; Wk.Name = FString::Printf(TEXT("51b_side_walk_%s"), Ph[i]); Wk.Script.WalkFwd = 1.f; Wk.SettleS = 5.f + 0.22f * i; Shots.Add(Wk);
					}
					for (int32 i = 0; i < 2; ++i)
					{
						FShot Gl = Sd; Gl.Name = FString::Printf(TEXT("51c_side_gallop_%s"), Ph[i]); Gl.Script.WalkFwd = 1.f; Gl.Script.bSprint = true; Gl.SettleS = 5.f + 0.15f * i;
						Gl.SideOffset = FVector(0.0, 2200.0, 150.0); Shots.Add(Gl);
					}
					// The face up close, standing: three-quarter and straight on.
					{
						FShot Fc = Sd; Fc.Name = TEXT("51g_face_3q"); Fc.SettleS = 4.5f; Fc.SideOffset = FVector(760.0, 330.0, 120.0); Fc.SideAim = FVector(270.0, 0.0, 95.0); Fc.SideFov = 20.f; Shots.Add(Fc);
						FShot Ff = Fc; Ff.Name = TEXT("51g_face_front"); Ff.SideOffset = FVector(800.0, 0.0, 110.0); Shots.Add(Ff);
						FShot Ag = Fc; Ag.Name = TEXT("54b_aim_stand_down"); Ag.Script.bOn = true; Ag.Script.bAim = true; Ag.Script.AimPitch = 1.1f; Shots.Add(Ag);
						Ag.Name = TEXT("54b_aim_stand_up"); Ag.Script.AimPitch = -0.7f; Shots.Add(Ag);
						FShot Rr = Fc; Rr.Name = TEXT("51h_rear_stand"); Rr.SideOffset = FVector(-1100.0, 450.0, 380.0); Rr.SideAim = FVector(0.0, 0.0, 60.0); Rr.SideFov = 34.f; Shots.Add(Rr);
					}
					FShot Fr = Sd; Fr.Name = TEXT("51d_front_walk"); Fr.Script.WalkFwd = 1.f; Fr.SettleS = 5.f; Fr.SideOffset = FVector(1300.0, 700.0, 120.0); Shots.Add(Fr);
					// Close on the legs: six moments of one walk cycle.
					for (int32 i = 0; i < 6; ++i)
					{
						FShot Lg = Sd; Lg.Name = FString::Printf(TEXT("51e_legs_walk_%d"), i); Lg.Script.WalkFwd = 1.f; Lg.SettleS = 5.f + 0.13f * i;
						Lg.SideOffset = FVector(120.0, 1500.0, 40.0); Lg.SideAim = FVector(120.0, 0.0, 30.0); Lg.SideFov = 24.f; Shots.Add(Lg);
					}
					// Paws up close at ground height: standing, four moments of the walk, and a low front three-quarter.
					for (int32 i = 0; i < 6; ++i)
					{
						FShot Pw = Sd; Pw.Name = FString::Printf(TEXT("51f_paw_%d"), i); Pw.Script.WalkFwd = i == 0 ? 0.f : 1.f; Pw.SettleS = 5.f + 0.17f * i;
						Pw.SideOffset = FVector(140.0, 480.0, 12.0); Pw.SideAim = FVector(140.0, 0.0, 10.0); Pw.SideFov = 22.f;
						if (i == 5) { Pw.Script.WalkFwd = 0.f; Pw.SideOffset = FVector(520.0, 260.0, 8.0); Pw.SideAim = FVector(150.0, 40.0, 8.0); }
						Shots.Add(Pw);
					}
				}
				// ... and in the air: cruising (two moments of the beat), slow, hovering, from below.
				{
					FShot Fs = Sk; Fs.bSide = true; Fs.PoseM.Z = 80.0; Fs.Script = ADragonPawn::FDragonScript(); Fs.Script.bOn = true; Fs.Script.Move = 1.f;
					Fs.PoseSpeed = 28.f; Fs.SideOffset = FVector(0.0, 1700.0, 100.0); Fs.SideFov = 45.f;
					Fs.Name = TEXT("50_side_fly_a"); Fs.SettleS = 3.f; Shots.Add(Fs);
					FShot Fb = Fs; Fb.Name = TEXT("50_side_fly_b"); Fb.SettleS = 3.25f; Shots.Add(Fb);
					FShot Sl = Fs; Sl.Name = TEXT("50b_side_slow"); Sl.PoseSpeed = 12.f; Sl.Script.Move = 0.f; Sl.SettleS = 1.2f; Shots.Add(Sl);
					FShot Hv2 = Fs; Hv2.Name = TEXT("50c_side_hover"); Hv2.PoseSpeed = 0.f; Hv2.Script.Move = 0.f; Shots.Add(Hv2);
					// The face while he hovers and bobs, close: six moments a fifth of a second apart; and legs while hovering.
					for (int32 i = 0; i < 6; ++i)
					{
						FShot Hf = Hv2; Hf.Name = FString::Printf(TEXT("50k_hover_face_%d"), i); Hf.SettleS = 3.f + 0.2f * i;
						Hf.SideOffset = FVector(650.0, 700.0, 180.0); Hf.SideAim = FVector(250.0, 0.0, 100.0); Hf.SideFov = 30.f; Shots.Add(Hf);
					}
					// Firing, close on the face: the jaw snapping open as the bolt leaves it.
					{
						const FVector Fw = FRotator(0.f, Hv2.PoseYaw, 0.f).Vector();
						for (int32 i = 0; i < 3; ++i)
						{
							static const float AtS[3] = { 0.035f, 0.065f, 0.16f };   // after the press
							FShot Fm = Hv2; Fm.Name = FString::Printf(TEXT("52_fire_mouth_%d"), i); Fm.SettleS = 3.f;
							Fm.SideOffset = FVector(650.0, 700.0, 180.0); Fm.SideAim = FVector(250.0, 0.0, 100.0); Fm.SideFov = 30.f;
							Fm.bDragonFires = true; Fm.Target = (Hv2.PoseM + Fw * 300.0 + FVector(0, 0, -20.0)) * 100.0;
							Fm.PlasmaLead = -(300.67f / 600.f - AtS[i]);
							Shots.Add(Fm);
						}
					}
					// Aiming: his head turns to the crosshair, down at the water and up at the sky.
					{
						FShot Ah = Hv2; Ah.SettleS = 3.f; Ah.Script.bAim = true;
						Ah.SideOffset = FVector(650.0, 700.0, 180.0); Ah.SideAim = FVector(250.0, 0.0, 100.0); Ah.SideFov = 30.f;
						Ah.Name = TEXT("54_aim_head_down"); Ah.Script.AimPitch = 1.15f; Shots.Add(Ah);
						Ah.Name = TEXT("54_aim_head_up"); Ah.Script.AimPitch = -0.9f; Shots.Add(Ah);
						// and to the side the camera is on (the right): he should look toward it
						Ah.Name = TEXT("54_aim_head_side"); Ah.Script.AimPitch = 0.2f; Ah.Script.AimYaw = 0.9f; Shots.Add(Ah);
						Ah.Name = TEXT("54_aim_head_side2"); Ah.Script.AimYaw = -0.9f; Shots.Add(Ah);
					}
					FShot Hl = Hv2; Hl.Name = TEXT("50l_hover_legs"); Hl.SideOffset = FVector(200.0, 1100.0, -250.0); Hl.SideAim = FVector(50.0, 0.0, -50.0); Hl.SideFov = 36.f; Shots.Add(Hl);
					FShot Ha = Hv2; Ha.Name = TEXT("50m_hover_above"); Ha.SideOffset = FVector(-700.0, 250.0, 800.0); Ha.SideAim = FVector(80.0, 0.0, 0.0); Ha.SideFov = 36.f; Shots.Add(Ha);
					// The tail fins from above-behind and straight behind, cruising and slow; one wingbeat in eight frames.
					// Where the legs go in flight: from below-side and from above-behind.
					FShot Lb2 = Fs; Lb2.Name = TEXT("50h_legs_below"); Lb2.SideOffset = FVector(100.0, 900.0, -600.0); Lb2.SideAim = FVector(50.0, 0.0, 0.0); Lb2.SideFov = 40.f; Shots.Add(Lb2);
					FShot Lt = Fs; Lt.Name = TEXT("50i_legs_above"); Lt.SideOffset = FVector(-700.0, 250.0, 800.0); Lt.SideAim = FVector(80.0, 0.0, 0.0); Lt.SideFov = 36.f; Shots.Add(Lt);
					FShot Ft = Fs; Ft.Name = TEXT("50e_fins_top"); Ft.SideOffset = FVector(-1300.0, 250.0, 700.0); Ft.SideAim = FVector(-350.0, 0.0, 0.0); Ft.SideFov = 32.f; Shots.Add(Ft);
					FShot Fb2 = Ft; Fb2.Name = TEXT("50f_fins_rear"); Fb2.SideOffset = FVector(-1500.0, 0.0, 120.0); Fb2.SideAim = FVector(0.0, 0.0, 0.0); Fb2.SideFov = 40.f; Shots.Add(Fb2);
					FShot Fs2 = Ft; Fs2.Name = TEXT("50g_fins_top_slow"); Fs2.PoseSpeed = 12.f; Fs2.Script.Move = 0.f; Fs2.SettleS = 1.2f; Shots.Add(Fs2);
					for (int32 i = 0; i < 8; ++i)
					{
						FShot Sq = Fs; Sq.Name = FString::Printf(TEXT("50h_beat_%d"), i); Sq.SettleS = 3.f + 0.18f * i; Shots.Add(Sq);
					}
					FShot Bl = Fs; Bl.Name = TEXT("50d_below_fly"); Bl.SideOffset = FVector(900.0, 900.0, -500.0); Bl.SideAim = FVector(0.0, 0.0, 0.0); Shots.Add(Bl);
				}
				// Standing in thick forest: the trees between the camera and the dragon must clear.
				if (TActorIterator<ADragonScatter> It(GetWorld()); It)
				{
					FVector Best = FVector::ZeroVector; float BestF = 0.f;
					for (int32 Ring = 1; Ring < 40 && BestF < 0.85f; ++Ring)
						for (int32 a = 0; a < 16; ++a)
						{
							const FVector Q = Turf + FVector(FMath::Cos(a * 0.3927), FMath::Sin(a * 0.3927), 0.0) * (Ring * 5000.0);
							const double G0 = W->HeightAt(Q.X, Q.Y);
							if (G0 < 1000.0 || FMath::Abs(W->HeightAt(Q.X + 1500.0, Q.Y) - G0) > 400.0 || FMath::Abs(W->HeightAt(Q.X, Q.Y + 1500.0) - G0) > 400.0) continue;
							const float Fo = It->ForestAt(Q.X, Q.Y);
							if (Fo > BestF) { BestF = Fo; Best = Q; }
						}
					if (BestF > 0.3f)
					{
						FShot Fs = Wa; Fs.Name = TEXT("45_forest"); Fs.PoseM = FVector(Best.X / 100.0, Best.Y / 100.0, W->HeightAt(Best.X, Best.Y) / 100.0);
						Fs.Script = ADragonPawn::FDragonScript(); Fs.Script.bOn = true; Fs.SettleS = 5.f;
						Shots.Add(Fs);
						FShot Fw = Fs; Fw.Name = TEXT("45b_forest_walk"); Fw.Script.WalkFwd = 1.f; Fw.SettleS = 5.f; Shots.Add(Fw);
					}
					UE_LOG(LogDragon, Display, TEXT("[Photo] forest pose: cover %.2f"), BestF);
				}
				const FVector Bay = Coast + D * 15000.0;
				FShot Sw = Sk; Sw.Name = TEXT("44_swim"); Sw.PoseM = FVector(Bay.X, Bay.Y, 500.0) / 100.0; Sw.PoseSpeed = 4.f; Sw.Script = ADragonPawn::FDragonScript();
				Sw.Script.bOn = true; Sw.Script.bLand = true; Sw.Script.WalkFwd = 1.f; Sw.SettleS = 8.f; Shots.Add(Sw);

				// The same coast in rain, and in a storm, from the player's seat.
				FShot Rn = Fl; Rn.Name = FString::Printf(TEXT("33_rain_%s"), *Nm); Rn.Weather = (uint8)EDragonWeather::Rain;
				Shots.Add(Rn);
				FShot Sm = Fi; Sm.Name = FString::Printf(TEXT("33b_storm_%s"), *Nm); Sm.Weather = (uint8)EDragonWeather::Storm; Sm.bDragonFires = false;
				Shots.Add(Sm);
			}
			if (k < 2)
			{
				FShot Fa = Fi; Fa.Name = FString::Printf(TEXT("31c_after_%s_%s"), *Kind[k], *Nm); Fa.PlasmaLead = 1.0f;   // fire and smoke a second on
				Shots.Add(Fa);
				FShot Fm = Fi; Fm.Name = FString::Printf(TEXT("31b_bolt_%s_%s"), *Kind[k], *Nm); Fm.PlasmaLead = -0.3f;   // the bolt on its way
				Shots.Add(Fm);
			}
		}
	}
	// Weather: a storm rolling over the home coast, and rain.
	{
		FShot St; St.Name = TEXT("22_storm"); St.Weather = (uint8)EDragonWeather::Storm; St.Hours = 15.f;
		St.Location = Home + FVector(-90000.0, 60000.0, 0.0);
		St.Location.Z = FMath::Max(0.0, W->HeightAt(St.Location.X, St.Location.Y)) + 22000.0;   // above the ground, wherever that is
		St.Rotation = Look(St.Location, Home + FVector(0, 0, 8000.0));
		Shots.Add(St);
		FShot Rn = St; Rn.Name = TEXT("22b_rain"); Rn.Weather = (uint8)EDragonWeather::Rain;
		Shots.Add(Rn);
		// Evening and dusk in each kind of weather (what F3/F4 get to in play).
		struct FEve { const TCHAR* N; EDragonWeather Wx; float H; };
		const FEve Eve[] = {
			{ TEXT("fair_1830"), EDragonWeather::Fair, 18.5f }, { TEXT("fair_1930"), EDragonWeather::Fair, 19.5f },
			{ TEXT("fair_2030"), EDragonWeather::Fair, 20.5f }, { TEXT("over_1930"), EDragonWeather::Overcast, 19.5f },
			{ TEXT("rain_1930"), EDragonWeather::Rain, 19.5f }, { TEXT("fog_1830"), EDragonWeather::Fog, 18.5f },
			{ TEXT("fog_2000"), EDragonWeather::Fog, 20.0f }, { TEXT("clear_2130"), EDragonWeather::Clear, 21.5f } };
		for (const FEve& E : Eve)
		{
			FShot Ev = St; Ev.Name = FString::Printf(TEXT("24_eve_%s"), E.N); Ev.Weather = (uint8)E.Wx; Ev.Hours = E.H;
			Shots.Add(Ev);
			FShot Ec = Chase; Ec.Name = FString::Printf(TEXT("24b_evechase_%s"), E.N); Ec.Weather = (uint8)E.Wx; Ec.Hours = E.H;
			Shots.Add(Ec);
		}
	}
	// Portraits for the app icon: the dragon coming at the camera, wings out, against the sky.
	{
		struct FIc { const TCHAR* N; FVector Off, Aim; float Fov, H; EDragonWeather Wx; };
		const FIc Ic[] = {
			{ TEXT("a_dusk"),  FVector(2600, 0, -420),  FVector(0, 0, 60),   34.f, 21.4f, EDragonWeather::Clear },
			{ TEXT("b_dusk"),  FVector(1500, 650, -160), FVector(250, 0, 80), 34.f, 21.4f, EDragonWeather::Clear },
			{ TEXT("c_night"), FVector(2600, 0, -420),  FVector(0, 0, 60),   34.f, 23.5f, EDragonWeather::Clear },
			{ TEXT("d_head"),  FVector(900, 380, 60),   FVector(380, 0, 110), 30.f, 21.2f, EDragonWeather::Clear },
			{ TEXT("e_storm"), FVector(2600, 0, -420),  FVector(0, 0, 60),   34.f, 17.0f, EDragonWeather::Storm },
			// in flight by day, as the player sees it: from above and to the side, sea and islands below
			{ TEXT("f_gold"),  FVector(1400, 1500, 700), FVector(100, 0, 40), 38.f, 17.6f, EDragonWeather::Fair },
			{ TEXT("g_day"),   FVector(1400, 1500, 700), FVector(100, 0, 40), 38.f, 13.0f, EDragonWeather::Fair },
			{ TEXT("h_gold3q"), FVector(2000, -900, 300), FVector(150, 0, 60), 36.f, 17.8f, EDragonWeather::Fair },
			{ TEXT("i_above"), FVector(500, 900, 1900),  FVector(200, 0, 0),  76.f, 16.5f, EDragonWeather::Fair } };
		for (const FIc& I : Ic)
		{
			FShot Ic1 = Close; Ic1.Name = FString::Printf(TEXT("90_icon_%s"), I.N);
			Ic1.CloseOffset = I.Off; Ic1.CloseAim = I.Aim; Ic1.CloseFov = I.Fov; Ic1.Hours = I.H; Ic1.Weather = (uint8)I.Wx;
			Shots.Add(Ic1);
		}
	}
	// The weather panel open over the chase view.
	{
		FShot Pn = Chase; Pn.Name = TEXT("23_panel"); Pn.bPanel = true;
		Shots.Add(Pn);
		FShot Ph = Chase; Ph.Name = TEXT("23a_hud"); Ph.bPanel = true; Ph.Hours = 17.f;
		Shots.Add(Ph);
		for (int32 Pg = 0; Pg < 3; ++Pg)
		{
			FShot Pm = Chase; Pm.Name = FString::Printf(TEXT("23b_menu%d"), Pg); Pm.bPanel = true; Pm.UiScreen = 1; Pm.UiPage = Pg; Pm.Hours = 17.f;
			Shots.Add(Pm);
		}
		Pn = Chase; Pn.Name = TEXT("23c_chart"); Pn.bPanel = true; Pn.UiScreen = 2; Pn.Hours = 17.f;
		Shots.Add(Pn);
	}
	// The chase again, once everything the dragon uses has certainly compiled.
	FShot Late = Chase; Late.Name = TEXT("99_chase_late");
	Shots.Add(Late);
	// Cutscenes (M1B): three moments of the test scene, held still. Deterministic: the camera is a
	// pure function of the scene time. After every other shot: a scene poses the dragon (hovering
	// still over the tarn shore) and nothing puts him back where he flew, so a plain shot after
	// these would film him somewhere else than it always has.
	{
		const float Ts[] = { 1.0f, 4.5f, 7.5f };
		const TCHAR* Ns[] = { TEXT("a"), TEXT("b"), TEXT("c") };
		for (int32 i = 0; i < 3; ++i)
		{
			FShot Sc; Sc.Name = FString::Printf(TEXT("scene_test_%s"), Ns[i]);
			Sc.SceneId = TEXT("test_scene"); Sc.SceneT = Ts[i]; Sc.bPanel = true; Sc.SettleS = 6.f;
			Shots.Add(Sc);
		}
	}
	// M5: the story gallery (IMPL_M5 §8), only when asked for (-AutoShotOnly=story_...): scenes held at a moment
	// (deterministic framing, as scene_test_), the hall roof played live by autoplay, and Varðvík's people staged.
	// Run with -Saga=9 so a chapter may start (Tools/mini.sh shot story_ TAG -Saga=9).
	{
		FString OnlyS;
		bool bStory = false;
		if (FParse::Value(FCommandLine::Get(), TEXT("AutoShotOnly="), OnlyS))
		{
			TArray<FString> Keep; OnlyS.ParseIntoArray(Keep, TEXT("+"));
			for (const FString& K : Keep) bStory |= K.StartsWith(TEXT("story"));
		}
		if (bStory)
		{
			struct FStoryShot { const TCHAR* Name; const TCHAR* Scene; float T; float Hours; uint8 Weather; bool bPanel; };
			const FStoryShot List[] = {
				{ TEXT("story_prologue_horns"), TEXT("prologue_horns"), 11.0f, 6.3f, 1, true },
				{ TEXT("story_ch01_ice"), TEXT("ch01_ice"), 7.5f, 5.5f, 5, false },
				{ TEXT("story_ch01_boil_toki"), TEXT("ch01_toki"), 9.0f, 7.5f, 1, true },
				{ TEXT("story_ch01_austrvarda_hook"), TEXT("ch01_austrvarda"), 5.5f, 21.f, 1, false },
				{ TEXT("story_ch02_empty_nets"), TEXT("ch02_empty_nets"), 7.0f, 22.f, 3, true },
				{ TEXT("story_ch02_hoodman"), TEXT("ch02_hoodman"), 9.5f, 22.4f, 3, true },
				{ TEXT("story_ch02_night_boat"), TEXT("ch02_night_boat"), 10.f, 22.6f, 3, false },
				{ TEXT("story_ch02_deedpost"), TEXT("ch02_deedpost"), 4.0f, 4.2f, 2, true } };
			for (const FStoryShot& L : List)
			{
				FShot Sc; Sc.Name = L.Name;
				Sc.SceneId = L.Scene; Sc.SceneT = L.T; Sc.bPanel = L.bPanel; Sc.SettleS = 8.f; Sc.Hours = L.Hours; Sc.Weather = L.Weather;
				Shots.Add(Sc);
			}
			// The Prologue with the game's own camera (the coffer's rocks crowd any scene camera inside the shelter): him
			// on Kistan's lip at dawn, turned back toward the shelter (the camera out over the drop), and just after the
			// drop, low over the surf with the wings open, flying out (the camera behind him, the face behind it).
			{
				FVector Mouth;
				float OpenYaw = 0.f;
				if (DragonStoryRefs::Resolve(GetWorld(), TEXT("lair:shelter_kistan.mouth"), Mouth, &OpenYaw))
				{
					FShot Wk = Chase; Wk.Name = TEXT("story_prologue_wake"); Wk.bPanel = false; Wk.Hours = 6.4f; Wk.Weather = 1;
					Wk.bPose = true; Wk.bPoseGround = true; Wk.PoseM = Mouth - FRotator(0.f, OpenYaw, 0.f).RotateVector(FVector(2.0, 0.0, 0.0)); Wk.PoseYaw = OpenYaw + 180.f;
					Wk.SettleS = 6.f;
					ADragonPawn::FDragonScript Still; Still.bOn = true; Wk.Script = Still;
					Shots.Add(Wk);
					FShot D = Chase; D.Name = TEXT("story_prologue_drop"); D.bPanel = false; D.Hours = 6.6f; D.Weather = 1;
					D.bPose = true; D.PoseM = Mouth + FRotator(0.f, OpenYaw, 0.f).RotateVector(FVector(30.0, 0.0, 0.0)); D.PoseM.Z = 30.0; D.PoseYaw = OpenYaw; D.PoseSpeed = 30.f;
					D.SettleS = 3.f;
					ADragonPawn::FDragonScript Fly; Fly.bOn = true; Fly.Move = 1.f; D.Script = Fly;
					Shots.Add(D);
				}
			}
			// Mór at her cairn (Ch II beat 4): her (the gaelwoman body) tending the fire, him at the heat beside it, the
			// verse's naming line in the subtitles; a fixed camera 9 m off her, at eye height.
			{
				const UGameInstance* GI = GetWorld() ? GetWorld()->GetGameInstance() : nullptr;
				const UDragonWorldSubsystem* WSub = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
				if (WSub && WSub->IsLoaded())
				{
					const FVector MorM(-47.0, -3458.0, WSub->HeightAt(-4700.0, -345800.0) / 100.0);
					// (FIX_WorldRealism) The old camera stood 8 m up the summit knoll looking down past her: the knoll, lit
					// by the beacon, filled the frame as a dome and she was a blob at its edge, the cairn out of the
					// picture. Now: low, 7 m down the slope from her and a little to her right, looking up - her in the
					// lower third, the built cairn and its fire on the skyline above her (cairn_vardfell, 511 m).
					const FVector CairnM(-34.4, -3446.9, WSub->HeightAt(-3440.0, -344690.0) / 100.0);
					const FVector2D Away = FVector2D(MorM.X - CairnM.X, MorM.Y - CairnM.Y).GetSafeNormal();
					const FVector2D Dir = Away.GetRotated(8.f);
					const FVector CamM(MorM.X + Dir.X * 8.5, MorM.Y + Dir.Y * 8.5, MorM.Z + 2.4);
					const FVector V1 = (MorM + FVector(0.0, 0.0, 0.9) - CamM).GetSafeNormal(), V2 = (CairnM + FVector(0.0, 0.0, 5.2) - CamM).GetSafeNormal();
					const FVector AtM = CamM + (V1 * 0.62 + V2 * 0.38) * 10.0;
					FShot M = Chase; M.Name = TEXT("story_ch02_mor_cairn"); M.bChase = false; M.bPanel = true; M.Hours = 22.3f; M.Weather = 3;
					M.Location = CamM * 100.0; M.Rotation = (AtM - CamM).Rotation(); M.CamFov = 58.f;
					M.StoryStage = TEXT("mor"); M.SettleS = 8.f;
					Shots.Add(M);
				}
			}
			// The hall roof: Chapter II's beat 12 with him gliding onto Fjallskáli's ridge by the perch assist (as M4b's
			// perch_roof_listen: 16 m off and 7 m up at 12 m/s, holding Land), the hall's story lines in the subtitles.
			if (const UDragonPlacesSubsystem* PS = UDragonPlacesSubsystem::Get(GetWorld()))
				if (const DragonCore::Places::Place* Pr = PS->FindPlace(TEXT("perch_0601")))
				{
					const FVector Top(Pr->PosM.X, Pr->PosM.Y, Pr->PosM.Z);
					FShot Hr = Chase; Hr.Name = TEXT("story_ch02_hall_roof"); Hr.bPanel = true; Hr.Hours = 22.2f; Hr.Weather = 3;
					Hr.StoryChapter = TEXT("ch02"); Hr.StoryBeat = TEXT("b12_hall"); Hr.SettleS = 16.f;
					Hr.bPose = true; Hr.PoseYaw = 225.f; Hr.PoseSpeed = 12.f;
					Hr.PoseM = Top - FRotator(0.f, 225.f, 0.f).RotateVector(FVector(16.0, 0.0, 0.0)) + FVector(0.0, 0.0, 7.0);
					Hr.bSide = true; Hr.SideOffset = FVector(700.0, -2100.0, 80.0); Hr.SideAim = FVector(-200.0, 0.0, -150.0); Hr.SideFov = 55.f;
					ADragonPawn::FDragonScript Ld; Ld.bOn = true; Ld.bLand = true; Hr.Script = Ld;
					Shots.Add(Hr);
				}
			// Varðvík's people awake and staring at him low over Naust-torg (the real skeletal islanders).
			{
				// (FIX_WorldRealism) The old long lens from the cove filled the frame with the cliff over the landing - a
				// wall of rock, with the people at its foot (several of them up its 40-70 degree banks) - and at 22:36 the
				// basalt read black. Now from over the water west of the landing, 165 m out and 18 m up, a 46-degree lens
				// looking east along the shore: the færings drawn up on the shingle, the sheds and net racks, the jetty,
				// the people on the level ground, a house's fire on the shelf above, him over the square; at 22:12, the
				// bright half of the short night (STORY_BIBLE: "the short bright night").
				FShot V = Chase; V.Name = TEXT("story_ch02_village"); V.bPanel = false; V.Hours = 22.2f; V.Weather = 2;
				V.bPose = true; V.PoseM = FVector(100.0, -2350.0, 28.0); V.PoseYaw = 270.f; V.PoseSpeed = 0.f;   // hovering over the square
				// camera (-66, -2335, 18) m, aim (84, -2340, 12) m (dragon yaw 270: forward (0, -1), right (1, 0); offsets cm)
				V.bSide = true; V.SideOffset = FVector(-1500.0, -16600.0, -1000.0); V.SideAim = FVector(-1000.0, -1600.0, -1600.0); V.SideFov = 46.f;
				V.StoryStage = TEXT("village"); V.SettleS = 12.f;   // (the eye adapts from the shot before)
				ADragonPawn::FDragonScript Hold; Hold.bOn = true; V.Script = Hold;
				Shots.Add(V);
			}
		}
	}
	// M1C: the interface gallery, only when asked for (-AutoShotOnly=ui_... or -UiShots), so the
	// ordinary gallery and 40-44 never change.
	if (FDragonUIShots::IsRequested())
	{
		FDragonUIShots::Plan(UiShots);
		for (int32 i = 0; i < UiShots.Num(); ++i)
		{
			FShot U = Chase; U.Name = UiShots[i].Name; U.bPanel = true; U.Hours = 17.f; U.UiShot = i; U.bUiFake = true;
			U.SettleS = 2.f + UiShots[i].SettleS;
			Shots.Add(U);
		}
	}
	// M2: the hunt gallery, only when asked for (-AutoShotOnly=hunt_... or -HuntShots), so the ordinary
	// gallery and 40-44 never change. Every hunt shot runs the dragon's own clock (Script.bOn, held
	// still): DragonHuntShots::Hold times its staging on it.
	bool bHuntShots = FParse::Param(FCommandLine::Get(), TEXT("HuntShots")) || FParse::Param(FCommandLine::Get(), TEXT("PeopleShots"));
	{
		FString Only;
		if (FParse::Value(FCommandLine::Get(), TEXT("AutoShotOnly="), Only))
		{
			TArray<FString> Keep; Only.ParseIntoArray(Keep, TEXT("+"));
			for (const FString& K : Keep) bHuntShots |= K.StartsWith(TEXT("hunt")) || K.StartsWith(TEXT("people")) || K.StartsWith(TEXT("story_ch03"))
				|| K.StartsWith(TEXT("story_ch04")) || K.StartsWith(TEXT("story_ch05")) || K.StartsWith(TEXT("story_ch06"));
		}
	}
	if (bHuntShots)
	{
		DragonHuntShots::Plan(GetWorld(), HuntShots);
		for (int32 i = 0; i < HuntShots.Num(); ++i)
		{
			const FDragonHuntShotSpec& Hp = HuntShots[i];
			FShot Hs; Hs.Name = Hp.Name; Hs.Hours = Hp.Hours; Hs.Weather = Hp.Weather; Hs.bPanel = Hp.bPanel; Hs.HuntShot = i; Hs.SettleS = Hp.SettleS;
			if (Hp.bChase)
			{
				Hs.bChase = true; Hs.bPose = true; Hs.PoseM = Hp.PoseM; Hs.PoseYaw = Hp.PoseYawDeg; Hs.bPoseGround = Hp.bPoseGround; Hs.PoseSpeed = Hp.PoseSpeed;
			}
			else
			{
				// Fixed: Stage poses the dragon itself (net_bloom, the parked shots); release must not re-pose him.
				Hs.Location = Hp.CamM * 100.0; Hs.Rotation = Hp.CamRot; Hs.CamFov = Hp.CamFov; Hs.PoseSpeed = -1.f;
			}
			Hs.Script.bOn = true;
			Shots.Add(Hs);
		}
	}
	// M3: the world gallery (Varðvík, settlements, Ketill, the dragon's look), only when asked for.
	if (DragonWorldShots::IsRequested())
	{
		DragonWorldShots::Plan(GetWorld(), WorldShots);
		for (int32 i = 0; i < WorldShots.Num(); ++i)
		{
			const FDragonWorldShotSpec& Wsp = WorldShots[i];
			FShot Ws; Ws.Name = Wsp.Name; Ws.Hours = Wsp.Hours; Ws.Weather = Wsp.Weather; Ws.WorldShot = i; Ws.SettleS = Wsp.SettleS;
			if (Wsp.bDragonClose)
			{
				Ws.bDragonClose = true; Ws.bPose = true; Ws.PoseM = Wsp.PoseM; Ws.PoseYaw = Wsp.PoseYawDeg; Ws.bPoseGround = Wsp.bPoseGround;
				Ws.CloseOffset = Wsp.CloseOffset; Ws.CloseAim = Wsp.CloseAim; Ws.CloseFov = Wsp.CloseFov;
			}
			else if (Wsp.bChase)
			{
				Ws.bChase = true; Ws.bPose = true; Ws.PoseM = Wsp.PoseM; Ws.PoseYaw = Wsp.PoseYawDeg; Ws.bPoseGround = Wsp.bPoseGround; Ws.PoseSpeed = Wsp.PoseSpeed;
				Ws.bSide = Wsp.bSide; Ws.SideOffset = Wsp.SideOffset; Ws.SideAim = Wsp.SideAim; Ws.SideFov = Wsp.SideFov;
				Ws.bDragonFires = Wsp.bFire; Ws.Target = Wsp.TargetM * 100.0; Ws.PlasmaLead = Wsp.FireLead;
			}
			else { Ws.Location = Wsp.CamM * 100.0; Ws.Rotation = Wsp.CamRot; Ws.CamFov = Wsp.CamFov; Ws.PoseSpeed = -1.f; }
			Ws.Script.bOn = true;
			Ws.bPanel = Wsp.bPanel;   // M4: dry_sprawl_hud
			Shots.Add(Ws);
		}
	}
}

bool ADragonPhotoDirector::CapturesWithUI(const FShot& S) const
{
	return S.UiShot >= 0 || (S.bPanel && UDragonUISubsystem::IsSlateUI());
}

bool ADragonPhotoDirector::Busy() const
{
#if WITH_EDITOR
	// Textures and meshes compile on first use in an editor build; until they finish
	// the renderer shows placeholders (the grey checker), so a shot would be a lie.
	if (GShaderCompilingManager && GShaderCompilingManager->GetNumRemainingJobs() > 0) return true;
	if (FTextureCompilingManager::Get().GetNumRemainingTextures() > 0) return true;
	if (FStaticMeshCompilingManager::Get().GetNumRemainingMeshes() > 0) return true;
#endif
	return false;
}

void ADragonPhotoDirector::Frame(const FShot& S)
{
	// A scene held by the previous shot lets go of the camera, sky and dragon first.
	if (ADragonSceneDirector* Sd = ADragonSceneDirector::Get(this); Sd && Sd->IsPlaying() && S.SceneId.IsNone()) Sd->Stop();
	// M4: every shot starts with a fresh dragon (fed, dry, a full Wind): a skim's wet wings must not sink the next
	// shot's hover. The needs shots set their own meters in Stage, after this.
	if (UDragonNeedsComponent* Needs = UDragonNeedsComponent::Get(this)) Needs->ResetForNewSaga();
	if (ADragonSky* Sky = ADragonSky::Get(this))
	{
		Sky->Hours = S.Hours;
		Sky->DayLengthMinutes = 0.f;      // hold the light still for the shot
		Sky->bAutoWeather = false;
		Sky->SetWeather((EDragonWeather)S.Weather, true);
	}
	APlayerController* PC = UGameplayStatics::GetPlayerController(this, 0);
	if (!PC) return;
	if (ADragonPlayerController* DPC = Cast<ADragonPlayerController>(PC))
	{
		DPC->bShowHud = S.bPanel;
		DPC->MenuPage = S.UiPage;
		DPC->SetScreen(S.UiScreen, false);   // no pause: the shot still has to settle
	}
	UiSince = 0.f;
	bUiCaptured = false;
	if (S.UiShot >= 0 && UiShots.IsValidIndex(S.UiShot))
	{
		FDragonUIShots::Apply(GetWorld(), UiShots[S.UiShot]);
		if (UiShots[S.UiShot].bTitleCamera) return;   // the title camera owns the view and the dragon
	}
	else if (UiShots.Num() > 0) FDragonUIShots::Finish(GetWorld());   // leaving the UI shots (a no-op once done)
	if (!S.SceneId.IsNone())
	{
		UDragonStoryDirector* SD = UDragonStoryDirector::Get(this);
		if (SD && !SD->IsLoaded()) SD->LoadAll();
		const DragonCore::SceneData* Data = SD ? SD->FindScene(S.SceneId) : nullptr;
		ADragonSceneDirector* Dir = ADragonSceneDirector::GetOrSpawn(GetWorld());
		if (Data && Dir) Dir->SeekAndHold(*Data, S.SceneT);
		else UE_LOG(LogDragon, Warning, TEXT("[Photo] %s: scene %s not found"), *S.Name, *S.SceneId.ToString());
		return;   // the scene owns the camera, the sky and the dragon
	}
	if (!S.StoryChapter.IsNone())
		if (UDragonStoryDirector* SD = UDragonStoryDirector::Get(this); SD && SD->StartChapter(S.StoryChapter) && !S.StoryBeat.IsNone())
		{
			SD->JumpToBeat(S.StoryBeat);
			if (S.bStoryAutoplay) SD->SetAutoplay(true);
		}
	if (S.StoryStage == FName(TEXT("mor")))
	{
		const UGameInstance* GI = GetWorld() ? GetWorld()->GetGameInstance() : nullptr;
		const UDragonWorldSubsystem* WSub = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
		// (FIX_WorldRealism) she turns three-quarters to the camera (down the slope, out over the sound), and a warm,
		// shadowless fill - the beacon's light off the wet turf and stone, which Lumen gives back too weakly at
		// night - lights her face and shawl: she reads as a person, not a lit blob.
		const FVector MorAt(-47.0, -3458.0, WSub ? WSub->HeightAt(-4700.0, -345800.0) / 100.0 : 0.0);
		const float FaceYaw = S.Rotation.Yaw + 180.f - 40.f;
		if (UDragonSettlementDirector* Vil = UDragonSettlementDirector::Get(this); Vil && WSub)
			Vil->Cast(TEXT("npc_mor"), FVector(-47.0, -3458.0, 0.0), FaceYaw, TEXT("tend"), TEXT("islander_gaelwoman"));
		if (WSub)
		{
			FActorSpawnParameters SP; SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			const FVector ToCam = (S.Location / 100.0 - MorAt).GetSafeNormal2D();
			const FVector FillM = MorAt + ToCam * 1.6 + FVector::CrossProduct(ToCam, FVector::UpVector) * 1.0 + FVector(0.0, 0.0, 2.0);
			if (APointLight* Fill = GetWorld()->SpawnActor<APointLight>(APointLight::StaticClass(), FTransform(FillM * 100.0), SP))
			{
				UPointLightComponent* LC = Fill->PointLightComponent;
				LC->SetMobility(EComponentMobility::Movable);
				LC->SetIntensityUnits(ELightUnits::Candelas);
				LC->SetIntensity(1.6f);
				LC->SetAttenuationRadius(520.f);
				LC->SetLightColor(FLinearColor(1.f, 0.62f, 0.36f));
				LC->SetCastShadows(false);
				LC->SetSourceRadius(60.f);
				Fill->SetLifeSpan(S.SettleS + 25.f);
			}
		}
		if (ADragonPawn* DP = Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(this, 0)); DP && WSub)
		{
			DP->PhotoGround(FVector(-19.0, -3437.0, WSub->HeightAt(-1900.0, -343700.0) / 100.0), 215.f);
			ADragonPawn::FDragonScript Still; Still.bOn = true; DP->SetScript(Still);
			if (UDragonNeedsComponent* N = DP->GetNeeds()) N->DebugSet(-1.f, -1.f, 0.8f, -1.f);   // wet from the drizzle: he sprawls at the heat
		}
		if (ADragonHearths* H = ADragonHearths::Get(this)) H->SetBeaconLit(TEXT("cairn_vardfell"), true);
		if (UDragonDialogueSubsystem* Dlg = UDragonDialogueSubsystem::Get(this)) Dlg->Say(TEXT("d.ch02.verse.4"));
	}
	if (S.StoryStage == FName(TEXT("village")))
		if (UDragonSettlementDirector* Vil = UDragonSettlementDirector::Get(this)) Vil->StageVillagers(FVector(84.0, -2330.0, 0.0), 22.f, 9, true);
	bFired = false;
	if (S.bDragonClose && Camera)
	{
		if (APawn* P = PC->GetPawn())
		{
			P->CustomTimeDilation = 0.f; // hold the pose for a sharp portrait
			const FVector F = P->GetActorForwardVector(), R = P->GetActorRightVector();
			const FVector At = P->GetActorLocation() + F * S.CloseAim.X + R * S.CloseAim.Y + FVector(0, 0, S.CloseAim.Z);
			const FVector From = P->GetActorLocation() + F * S.CloseOffset.X + R * S.CloseOffset.Y + FVector(0, 0, S.CloseOffset.Z);
			Camera->SetActorLocationAndRotation(From, (At - From).Rotation());
			Camera->GetCameraComponent()->SetFieldOfView(S.CloseFov);
			PC->SetViewTarget(Camera);
		}
	}
	else if (S.bChase)
	{
		if (APawn* P = PC->GetPawn())
		{
			P->CustomTimeDilation = 1.f;
			PosePawn(S);
			if (S.bSide && Camera) { Camera->GetCameraComponent()->SetFieldOfView(S.SideFov); PC->SetViewTarget(Camera); }
			else PC->SetViewTarget(P);
		}
	}
	else if (Camera)
	{
		Camera->GetCameraComponent()->SetFieldOfView(S.CamFov);   // 60 unless the shot says
		Camera->SetActorLocationAndRotation(S.Location, S.Rotation);
		PC->SetViewTarget(Camera);
	}
	// Diagnostics: what is under the view, and how high.
	FVector At = PC->PlayerCameraManager ? PC->PlayerCameraManager->GetCameraLocation() : S.Location;
	if (!S.bChase) At = S.Location;
	TArray<FHitResult> Hits;
	FCollisionQueryParams Q(SCENE_QUERY_STAT(PhotoProbe), true);
	GetWorld()->LineTraceMultiByChannel(Hits, FVector(At.X, At.Y, 300000.0), FVector(At.X, At.Y, -100000.0), ECC_Visibility, Q);
	FString Under;
	for (const FHitResult& H : Hits) Under += FString::Printf(TEXT(" [%s z=%.1fm]"), H.GetActor() ? *H.GetActor()->GetName() : TEXT("?"), H.ImpactPoint.Z / 100.0);
	const UDragonWorldSubsystem* W = GetGameInstance() ? GetGameInstance()->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	UE_LOG(LogDragon, Display, TEXT("[Photo] %s cam z=%.0fm, heightmap z=%.1fm, traces:%s"), *S.Name, At.Z / 100.0,
		W ? W->HeightAt(At.X, At.Y) / 100.0 : -1.0, *Under);
	// M2: a hunt shot stages the camp (people, nets, the cart) once framed, then freezes it.
	if (S.HuntShot >= 0 && HuntShots.IsValidIndex(S.HuntShot))
	{
		if (!S.bChase && Camera) Camera->GetCameraComponent()->SetFieldOfView(S.CamFov);
		DragonHuntShots::Stage(GetWorld(), HuntShots[S.HuntShot]);
	}
	// M3: a world shot sets its flags, prewarms the hearths and hides or poses the dragon once framed.
	if (S.WorldShot >= 0 && WorldShots.IsValidIndex(S.WorldShot)) DragonWorldShots::Stage(GetWorld(), WorldShots[S.WorldShot]);
}

void ADragonPhotoDirector::PosePawn(const FShot& S)
{
	if (ADragonPawn* DP = Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(this, 0)))
	{
		if (S.bPose && S.bPoseGround) DP->PhotoGround(S.PoseM, S.PoseYaw);
		else if (S.bPose) DP->PhotoPose(S.PoseM, S.PoseYaw);
		if (S.PoseSpeed >= 0.f) DP->PhotoSpeed(S.PoseSpeed);
		DP->SetScript(S.Script);
	}
}

void ADragonPhotoDirector::HoldPawn(bool bHold)
{
	if (APawn* P = UGameplayStatics::GetPlayerPawn(this, 0)) P->CustomTimeDilation = bHold ? 0.f : 1.f;
}

void ADragonPhotoDirector::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const bool bMech = Shots.IsValidIndex(Index) && (Shots[Index].Script.bOn || Shots[Index].PoseSpeed >= 0.f);
	if (bMech && !bReleased) HoldPawn(true);
	if (Busy())
	{
		if (bMech) HoldPawn(true);   // shaders compiling: everything waits, the dragon too
		Warmup = 0.f;
		static double LastLog = 0.0;
		const double Now = FPlatformTime::Seconds();
#if WITH_EDITOR
		if (Now - LastLog > 30.0 && GShaderCompilingManager)
		{
			LastLog = Now;
			UE_LOG(LogDragon, Display, TEXT("[Photo] waiting: %d shaders, %d textures, %d meshes"), GShaderCompilingManager->GetNumRemainingJobs(),
				FTextureCompilingManager::Get().GetNumRemainingTextures(), FStaticMeshCompilingManager::Get().GetNumRemainingMeshes());
		}
#endif
		return;
	}
	if (bMech && bReleased) HoldPawn(false);
	Warmup += DeltaSeconds;
	if (Warmup < 5.f) { if (bMech) HoldPawn(true); return; }

	if (Index < 0)
	{
		Index = 0;
		Timer = 0.f;
		bShotRequested = false;
		Frame(Shots[0]);
		return;
	}
	if (!Shots.IsValidIndex(Index))
	{
		UE_LOG(LogDragon, Display, TEXT("[Photo] all shots done"));
		if (UiShots.Num()) FDragonUIShots::Finish(GetWorld());
		RestorePlayerLevels();
		FPlatformMisc::RequestExit(false, TEXT("AutoShot done"));
		SetActorTickEnabled(false);
		return;
	}

	UiSince += DeltaSeconds;   // the UI shot's own clock since Apply (FDragonUIShots::IsReady)
	// Hold each view until the vegetation around it has been generated.
	bool bScatterBusy = false;
	for (TActorIterator<ADragonScatter> It(GetWorld()); It; ++It) bScatterBusy |= It->IsBusy();
	if (bMech && !bReleased)
	{
		// Hold him still until the trees and grass are in, then start the clock and let go.
		Wait += DeltaSeconds;
		if (bScatterBusy && Wait < 90.f) return;
		// Start the clock from a fresh pose, whatever happened while we waited.
		bReleased = true; Timer = 0.f; HoldPawn(false);
		PosePawn(Shots[Index]);
	}
	if (!bShotRequested && bScatterBusy && Timer < 60.f && !bMech) { Timer += DeltaSeconds * 0.25f; return; }
	Timer += DeltaSeconds;
	const FShot& S = Shots[Index];
	// Scripted shots run on the dragon's own clock, so the shutter catches the moment asked for.
	if (bMech && S.Script.bOn)
		if (const ADragonPawn* DP = Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(this, 0))) Timer = DP->GetScriptTime();
	const float Settle = S.SettleS > 0.f ? S.SettleS : S.bChase ? 4.f : SettleSeconds;
	// M2: the hunt shot's timed staging runs on the dragon's clock once he is released.
	if (S.HuntShot >= 0 && HuntShots.IsValidIndex(S.HuntShot) && bReleased) DragonHuntShots::Hold(GetWorld(), HuntShots[S.HuntShot], Timer);
	// M4: the needs shots (riding the world gallery) script him on the same clock.
	if (S.WorldShot >= 0 && WorldShots.IsValidIndex(S.WorldShot) && bReleased) DragonWorldShots::Hold(GetWorld(), WorldShots[S.WorldShot], Timer);
	// Side camera: rides beside the dragon, level, wherever it goes.
	if (S.bSide && Camera)
		if (const APawn* P = UGameplayStatics::GetPlayerPawn(this, 0))
		{
			const FRotator Yaw(0.f, P->GetActorRotation().Yaw, 0.f);
			const FVector F = Yaw.Vector(), R = FRotationMatrix(Yaw).GetUnitAxis(EAxis::Y);
			const FVector L = P->GetActorLocation();
			const FVector From = L + F * S.SideOffset.X + R * S.SideOffset.Y + FVector(0, 0, S.SideOffset.Z);
			const FVector At = L + F * S.SideAim.X + R * S.SideAim.Y + FVector(0, 0, S.SideAim.Z);
			Camera->SetActorLocationAndRotation(From, (At - From).Rotation());
		}
	// Landscape grass builds lazily around the camera; build this view's synchronously.
	if (!bShotRequested && !bGrassBuilt && Timer >= Settle - 2.f)
	{
		bGrassBuilt = true;
		if (ULandscapeSubsystem* LS = GetWorld()->GetSubsystem<ULandscapeSubsystem>())
		{
			const APlayerController* PC = GetWorld()->GetFirstPlayerController();
			TArray<FVector> Cams;
			if (PC && PC->PlayerCameraManager) Cams.Add(PC->PlayerCameraManager->GetCameraLocation());
			LS->RegenerateGrass(false, true, Cams.Num() ? TOptional<TArrayView<FVector>>(TArrayView<FVector>(Cams)) : TOptional<TArrayView<FVector>>());
		}
	}
	// Plasma shots: launch a bolt so it bursts PlasmaLead seconds before the shutter.
	if (S.bPlasma && !bFired && !bShotRequested)
	{
		const float Flight = 0.4f;                    // seconds of flight (240 m at 600 m/s)
		const float FireAt = Settle - Flight - FMath::Max(0.f, S.PlasmaLead) + FMath::Max(0.f, -S.PlasmaLead);
		if (Timer >= FireAt)
		{
			bFired = true;
			const FVector From = S.Target + FVector(-16000.0, 14000.0, 11000.0).GetSafeNormal() * 24000.0;
			const FVector Dir = (S.Target - From).GetSafeNormal();
			FActorSpawnParameters SP; SP.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
			if (ADragonPlasma* B = GetWorld()->SpawnActor<ADragonPlasma>(ADragonPlasma::StaticClass(), From, Dir.Rotation(), SP)) B->Launch(Dir * 60000.0);
		}
	}
	// The dragon's own shot: fire when bolt flight + lead = time left to the shutter.
	if (S.bDragonFires && !bFired && !bShotRequested)
	{
		if (ADragonPawn* DP = Cast<ADragonPawn>(UGameplayStatics::GetPlayerPawn(this, 0)))
		{
			const float Flight = (float)(FVector::Dist(DP->GetPosM() * 100.0, S.Target) / 60000.0);
			if (Timer >= Settle - Flight - S.PlasmaLead) { bFired = true; DP->PhotoFire(S.Target / 100.0); }
		}
	}
	if (!bShotRequested && Timer >= Settle)
	{
		const FString File = OutDir / (S.Name + Tag + TEXT(".png"));
		if (CapturesWithUI(S))
		{
			// Slate is not in a scene capture: UI shots and every HUD shot capture the window (or composite).
			const FDragonUIShotSpec Spec = S.UiShot >= 0 ? UiShots[S.UiShot] : FDragonUIShotSpec();
			if (S.UiShot >= 0 && !FDragonUIShots::IsReady(GetWorld(), Spec, UiSince)) return;
			TWeakObjectPtr<ADragonPhotoDirector> Self(this);
			FDragonUIShots::Capture(GetWorld(), Spec, File, [Self](bool, EDragonUICapture) { if (Self.IsValid()) Self->bUiCaptured = true; });
		}
		else FScreenshotRequest::RequestScreenshot(File, false, false);
		if (const APawn* PP = UGameplayStatics::GetPlayerPawn(this, 0))
		{
			FRotator AttR = FRotator::ZeroRotator;
			for (const UActorComponent* C : PP->GetComponents())
				if (C->GetFName() == TEXT("Attitude")) AttR = Cast<USceneComponent>(C)->GetComponentRotation();
			UE_LOG(LogDragon, Display, TEXT("[Photo] shutter t=%.2f pawn z=%.2fm attitude pitch=%.1f roll=%.1f"), Timer, PP->GetActorLocation().Z / 100.f, AttR.Pitch, AttR.Roll);
		}
		bShotRequested = true;
		UE_LOG(LogDragon, Display, TEXT("[Photo] %s"), *File);
	}
	else if (bShotRequested && Timer >= Settle + 1.5f && (bUiCaptured || !CapturesWithUI(S)))
	{
		if (S.HuntShot >= 0) DragonHuntShots::Finish(GetWorld());
		if (S.WorldShot >= 0 && WorldShots.IsValidIndex(S.WorldShot)) DragonWorldShots::Finish(GetWorld(), WorldShots[S.WorldShot]);
		++Index;
		Timer = 0.f;
		bShotRequested = false;
		bGrassBuilt = false;
		bReleased = false; Wait = 0.f;
		if (Shots.IsValidIndex(Index)) Frame(Shots[Index]);
	}
}
