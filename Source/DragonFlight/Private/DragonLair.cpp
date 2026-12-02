#include "DragonLair.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonHoard.h"
#include "DragonHuntSubsystem.h"
#include "DragonIds.h"
#include "DragonNeedsComponent.h"
#include "DragonPawn.h"
#include "DragonPlacesSubsystem.h"
#include "DragonPrompts.h"
#include "DragonSaveGame.h"
#include "DragonSky.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Core/DragonLairCore.h"
#include "Components/StaticMeshComponent.h"
#include "Engine/GameInstance.h"
#include "Engine/StaticMesh.h"
#include "Engine/World.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Misc/CommandLine.h"
#include "Misc/Parse.h"
#include "Misc/Paths.h"

// The lairs (DragonLair.h; Docs/Design/IMPL_M4.md §11.2).

namespace
{
	constexpr double M = 100.0;
	const FName HomeFlag(TEXT("lair.home"));

	bool Lair_ReadLayout(DragonCore::Json& Out)
	{
		// The tool's output (editor and -game runs: the source wins), else the packaged copy beside World.json.
		for (const FString& P : { FPaths::ProjectDir() / TEXT("Data/World/LairKit.json"), FPaths::ProjectContentDir() / TEXT("WorldData/LairKit.json") })
		{
			std::string Text, Err;
			if (!DragonBridge::ReadFileUtf8(FPaths::ConvertRelativePathToFull(P), Text)) continue;
			if (DragonCore::Json::Parse(Text, Out, &Err)) return true;
			UE_LOG(LogDragon, Warning, TEXT("[Lair] %s: %s"), *P, *DragonBridge::ToF(Err));
		}
		return false;
	}

	/** A Blender piece matrix (row-major, column vectors, metres) as UE's: S*M*S with S = diag(1, -1, 1), x100 cm. */
	FTransform Lair_Piece(const DragonCore::Json& Mj)
	{
		double B[4][4];
		for (int32 r = 0; r < 4; ++r) for (int32 c = 0; c < 4; ++c) B[r][c] = Mj.At((size_t)(r * 4 + c)).AsNumber(r == c ? 1.0 : 0.0);
		const double Sgn[3] = { 1.0, -1.0, 1.0 };
		FMatrix U = FMatrix::Identity;
		for (int32 i = 0; i < 3; ++i)
			for (int32 j = 0; j < 3; ++j)
				U.M[j][i] = Sgn[i] * B[i][j] * Sgn[j];   // UE rows are the images of the basis vectors (row j = column j)
		U.M[3][0] = B[0][3] * M;
		U.M[3][1] = -B[1][3] * M;
		U.M[3][2] = B[2][3] * M;
		return FTransform(U);
	}

	FVector Lair_Point(const DragonCore::Json& P) { return FVector(P.At(0).AsNumber(), -P.At(1).AsNumber(), P.At(2).AsNumber()); }
}

ADragonLair::ADragonLair()
{
	PrimaryActorTick.bCanEverTick = true;
	PrimaryActorTick.TickInterval = 0.f;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

bool ADragonLair::IsDisabled() { return FParse::Param(FCommandLine::Get(), TEXT("NoLairs")); }

ADragonLair* ADragonLair::Find(const UObject* WorldContext, FName Id)
{
	UWorld* W = WorldContext ? WorldContext->GetWorld() : nullptr;
	if (!W) return nullptr;
	for (TActorIterator<ADragonLair> It(W); It; ++It) if (It->GetLairId() == Id) return *It;
	return nullptr;
}

ADragonPawn* ADragonLair::GetPawn() const
{
	APlayerController* PC = GetWorld() ? GetWorld()->GetFirstPlayerController() : nullptr;
	return PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr;
}

bool ADragonLair::FitSite(const UDragonWorldSubsystem* W, const FVector& NearM, FVector& OutOriginM, float& OutOpenYawDeg)
{
	if (!W) return false;
	auto H = [W](double X, double Y) { return W->HeightAt(X * M, Y * M) / M; };
	double BestScore = -1e18;
	bool bFound = false;
	for (double R = 0.0; R <= 140.0; R += 4.0)
	{
		const int32 N = R <= 0.0 ? 1 : FMath::Max(8, FMath::RoundToInt(2.0 * PI * R / 4.0));
		for (int32 k = 0; k < N; ++k)
		{
			const double A = 2.0 * PI * k / N;
			const double X = NearM.X + FMath::Cos(A) * R, Y = NearM.Y + FMath::Sin(A) * R;
			const double H0 = H(X, Y);
			if (H0 < 0.4 || W->IsInLake(X * M, Y * M, H0 * M)) continue;   // dry, not a lake's bed
			bool bLevel = true;
			for (int32 j = 0; j < 8 && bLevel; ++j)
			{
				const double B = PI * j / 4.0;
				bLevel = FMath::Abs(H(X + FMath::Cos(B) * 5.0, Y + FMath::Sin(B) * 5.0) - H0) <= 1.2 && FMath::Abs(H(X + FMath::Cos(B) * 9.0, Y + FMath::Sin(B) * 9.0) - H0) <= 2.5;
			}
			if (!bLevel) continue;
			// The steepest rise round it: its back.
			double Rise = 0.0, RiseA = 0.0;
			for (int32 j = 0; j < 16; ++j)
			{
				const double B = 2.0 * PI * j / 16.0;
				double Mx = -1e9;
				for (double S2 = 10.0; S2 <= 26.0; S2 += 4.0) Mx = FMath::Max(Mx, H(X + FMath::Cos(B) * S2, Y + FMath::Sin(B) * S2));
				if (Mx - H0 > Rise) { Rise = Mx - H0; RiseA = B; }
			}
			if (Rise < 10.0) continue;
			const double Score = FMath::Min(Rise, 30.0) - 0.08 * R;
			if (Score > BestScore)
			{
				BestScore = Score;
				OutOriginM = FVector(X, Y, H0);
				OutOpenYawDeg = (float)FMath::RadiansToDegrees(RiseA + PI);   // open away from the rise
				bFound = true;
			}
		}
		if (bFound && R > 60.0) break;   // the nearest band that has one, give or take
	}
	return bFound;
}

bool ADragonLair::ResolveSite(const UObject* WorldContext, FName Id, FVector& OutOriginM, float& OutOpenYawDeg)
{
	const DragonCore::Lair::LairDef* Def = DragonCore::Lair::Find(DragonBridge::ToStd(Id));
	const UGameInstance* GI = WorldContext && WorldContext->GetWorld() ? WorldContext->GetWorld()->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* W = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	const UDragonPlacesSubsystem* PS = UDragonPlacesSubsystem::Get(WorldContext);
	if (!Def || !W) return false;
	if (*Def->PlaceId)
	{
		const DragonCore::Places::Place* P = PS ? PS->GetIndex().FindPlace(Def->PlaceId) : nullptr;
		if (!P) return false;
		const FVector At(P->PosM.X, P->PosM.Y, P->PosM.Z);
		if (!FitSite(W, At, OutOriginM, OutOpenYawDeg))
		{
			OutOriginM = At;
			OutOpenYawDeg = (float)P->YawDeg;
		}
		return true;
	}
	OutOriginM = FVector(Def->AtX, Def->AtY, W->HeightAt(Def->AtX * M, Def->AtY * M) / M);
	OutOpenYawDeg = (float)Def->FaceYawDeg;
	return true;
}

bool ADragonLair::Build()
{
	const DragonCore::Lair::LairDef* Def = DragonCore::Lair::Find(DragonBridge::ToStd(LairId));
	UGameInstance* GI = GetGameInstance();
	const UDragonWorldSubsystem* W = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	const UDragonPlacesSubsystem* PS = UDragonPlacesSubsystem::Get(this);
	if (!Def || !W || !W->IsLoaded() || !PS || !PS->IsLoaded()) return false;
	if (!ResolveSite(this, LairId, OriginM, OpenYawDeg))
	{
		UE_LOG(LogDragon, Warning, TEXT("[Lair] %s: no place %s in Places.json: not built"), *LairId.ToString(), ANSI_TO_TCHAR(Def->PlaceId));
		return true;
	}
	DragonCore::Json J;
	if (!Lair_ReadLayout(J)) { UE_LOG(LogDragon, Warning, TEXT("[Lair] no Data/World/LairKit.json (Tools/LairKit/build_lair_kit.py): %s not built"), *LairId.ToString()); return true; }
	const DragonCore::Json& V = J.Get("variants").Get(Def->Variant);
	if (!V.IsObject()) { UE_LOG(LogDragon, Warning, TEXT("[Lair] LairKit.json has no variant %s"), ANSI_TO_TCHAR(Def->Variant)); return true; }
	const FTransform Place(FRotator(0.f, OpenYawDeg, 0.f), OriginM * M);
	SetActorLocationAndRotation(OriginM * M, FRotator(0.f, OpenYawDeg, 0.f));
	int32 NPieces = 0, NMissing = 0, NPlinth = 0;
	auto AddMesh = [this](UStaticMesh* Mesh, const FTransform& X, bool bCollide) -> UStaticMeshComponent*
	{
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this, NAME_None, RF_Transient);
		C->SetStaticMesh(Mesh);
		C->SetMobility(EComponentMobility::Movable);   // (a Static child under the actor's movable root does not attach)
		C->SetCollisionEnabled(bCollide ? ECollisionEnabled::QueryOnly : ECollisionEnabled::NoCollision);
		C->SetCollisionResponseToAllChannels(ECR_Block);
		C->SetCanEverAffectNavigation(false);
		C->SetupAttachment(RootComponent);
		C->SetWorldTransform(X);
		C->RegisterComponent();
		Pieces.Add(C);
		return C;
	};
	const DragonCore::Json& PL = V.Get("pieces");
	// (FIX_WorldRealism) The lairs' back wall: the kit's ground-level back pieces (local x < -10.5) are a mountainside
	// scan stretched 1.7x wide and a coastal-cliff strip scaled 0.6 x 0.7 - behind the bed they read as one flat, painted
	// plane. They give way to three unstretched rock faces (below); Kistan's coffer keeps its own.
	UStaticMesh* WallFace = Def->bClaimable ? LoadObject<UStaticMesh>(nullptr, TEXT("/Game/World/Models/cliffs/rock_face_01/rock_face_01_2k_ue/StaticMeshes/rock_face_01_2k_ue.rock_face_01_2k_ue"), nullptr, LOAD_NoWarn | LOAD_Quiet) : nullptr;
	for (size_t i = 0; i < PL.Size(); ++i)
	{
		const DragonCore::Json& E = PL.At(i);
		const FString Path = DragonBridge::ToF(E.Str("mesh"));
		if (WallFace && E.Get("m").Size() >= 12 && E.Get("m").At(3).AsNumber() < -10.5 && E.Get("m").At(11).AsNumber() < 1.0
			&& (Path.Contains(TEXT("mountainside")) || Path.Contains(TEXT("coastal_cliff")))) continue;
		const FString Obj = Path + TEXT(".") + FPaths::GetBaseFilename(Path);
		UStaticMesh* Mesh = LoadObject<UStaticMesh>(nullptr, *Obj, nullptr, LOAD_NoWarn | LOAD_Quiet);
		if (!Mesh) { ++NMissing; continue; }
		const bool bFern = Path.Contains(TEXT("/ground/"));
		AddMesh(Mesh, Lair_Piece(E.Get("m")) * Place, !bFern);
		++NPieces;
	}
	// Plinth rocks: wherever the ground falls away from the floor's edge, a rock stands under it so the shelter never floats.
	if (UStaticMesh* Block = LoadObject<UStaticMesh>(nullptr, TEXT("/Game/World/Models/cliffs/mountainside/mountainside_2k_ue/StaticMeshes/mountainside_2k_ue.mountainside_2k_ue"), nullptr, LOAD_NoWarn | LOAD_Quiet))
	{
		const double Ring = V.Num("plinth", 9.0);
		for (int32 k = 0; k < 12; ++k)
		{
			const double A = 2.0 * PI * k / 12.0;
			const FVector Local(FMath::Cos(A) * Ring - 2.0, FMath::Sin(A) * Ring, 0.0);
			const FVector At = OriginM + FRotator(0.f, OpenYawDeg, 0.f).RotateVector(Local);
			const double G = W->HeightAt(At.X * M, At.Y * M) / M;
			const double Drop = OriginM.Z - G;
			if (Drop < 2.5 || Drop > 30.0 || NPlinth >= 6) continue;
			// mountainside: 10.2 wide, 5.2 deep, 10.5 tall; face out from the shelter, from 2 m under the ground up to the floor.
			const double H = Drop + 2.0;
			const float FaceYaw = OpenYawDeg + (float)FMath::RadiansToDegrees(A);
			const FTransform X(FRotator(0.f, FaceYaw - 90.f, 0.f), FVector(At.X, At.Y, G - 2.0) * M, FVector(0.9, 0.9, H / 10.5));
			AddMesh(Block, X, true);
			++NPlinth;
		}
	}
	// (FIX_WorldRealism) The back wall: three scanned rock faces, unstretched (~13 m wide, ~9 m tall), in a shallow
	// horseshoe behind the bed - one straight back, two turned in from the sides - their feet below the floor, their faces
	// toward the mouth, at the foot of the hill's rise behind the bed.
	int32 NWall = 0;
	if (WallFace)
	{
		// (bearing from the mouth's axis, scale) - each stands at the toe of the hill's rise along its bearing (where the
		// ground first lifts 0.5 m off the floor), else 11 m back; never within 1.8 m behind the bed
		struct FSpot { float Bearing; float Turn; float S; };
		const FSpot Spots[] = { { 180.f, 0.f, 2.7f }, { 145.f, -38.f, 2.4f }, { 215.f, 38.f, 2.5f } };
		const FBox FB = WallFace->GetBoundingBox();
		for (const FSpot& Sp : Spots)
		{
			// facing +X local (toward the mouth), turned in; the scan's face is its local +Y
			const float Yaw = OpenYawDeg + Sp.Turn;
			const FVector Face = FRotator(0.f, Yaw, 0.f).Vector();
			const FVector Dir = FRotator(0.f, OpenYawDeg + Sp.Bearing, 0.f).Vector();
			double Toe = 11.0;
			for (double D = 5.0; D <= 16.0; D += 0.5)
				if (W->HeightAt((OriginM.X + Dir.X * D) * M, (OriginM.Y + Dir.Y * D) * M) / M > OriginM.Z + 0.5) { Toe = D; break; }
			// (he lies curled on the bed facing the mouth: 1.8 m behind its centre is clear of him)
			const double BedBack = FMath::Abs(V.Get("bed").At(0).AsNumber(-5.0)) + 1.8;
			Toe = FMath::Max(Toe - 0.6, BedBack);
			const FVector FrontM = OriginM + Dir * Toe;
			const FVector At = FrontM - Face * (FB.Max.Y / M * Sp.S);
			const FTransform X(FRotator(0.f, Yaw - 90.f, 0.f), FVector(At.X, At.Y, OriginM.Z - 1.4) * M, FVector(Sp.S));
			// visual only: the hill behind it is the wall he meets
			if (UStaticMeshComponent* C = AddMesh(WallFace, X, false)) { C->SetCollisionEnabled(ECollisionEnabled::NoCollision); ++NWall; }
		}
	}
	// The bed.
	const DragonCore::Json& Bed = V.Get("bed");
	BedM = OriginM + FRotator(0.f, OpenYawDeg, 0.f).RotateVector(Lair_Point(Bed));
	if (UStaticMesh* BedMesh = DragonHoard::LoadKitMesh(TEXT("/Game/World/Lair"), TEXT("bracken_bed")))
		AddMesh(BedMesh, FTransform(FRotator(0.f, OpenYawDeg, 0.f), BedM * M), false);
	else UE_LOG(LogDragon, Warning, TEXT("[Lair] no /Game/World/Lair/bracken_bed (builder X -AnimalKitOnly)"));
	BedYawDeg = OpenYawDeg - (float)Bed.At(3).AsNumber();   // he lies facing the mouth, his back to the wall
	// The shelf's sockets.
	const DragonCore::Json& Sh = V.Get("shelf");
	SocketsM.Reset();
	for (size_t i = 0; i < Sh.Size(); ++i) SocketsM.Add(OriginM + FRotator(0.f, OpenYawDeg, 0.f).RotateVector(Lair_Point(Sh.At(i))));
	ShelfM = SocketsM.Num() ? SocketsM[0] : BedM;
	UE_LOG(LogDragon, Display, TEXT("[Lair] %s (%s) built at (%.0f, %.0f, %.1f) opening yaw %.0f: %d pieces (%d missing), %d plinth rocks, %d back-wall faces, bed at (%.0f, %.0f), %d shelf sockets"),
		*LairId.ToString(), ANSI_TO_TCHAR(Def->Variant), OriginM.X, OriginM.Y, OriginM.Z, OpenYawDeg, NPieces, NMissing, NPlinth, NWall, BedM.X, BedM.Y, SocketsM.Num());
	RefreshHoard();
	return true;
}

void ADragonLair::SetShotHoard(const TArray<FName>& Items)
{
	ShotHoard = Items;
	HoardShown = -1;
	RefreshHoard();
}

void ADragonLair::RefreshHoard()
{
	if (!bBuilt && SocketsM.Num() == 0) return;
	// Only the lair he calls home shows the Hoard (the shots show theirs anywhere).
	const UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	const int32 Home = WS ? WS->GetFlag(HomeFlag) : 0;
	const DragonCore::Lair::LairDef* Def = DragonCore::Lair::Find(DragonBridge::ToStd(LairId));
	const bool bHere = ShotHoard.Num() > 0 || (Def && (Def->FlagIndex == (Home > 0 ? Home : 1)));
	TArray<DragonHoard::FItem> Items;
	if (bHere) DragonHoard::GetHeld(this, Items, &ShotHoard);
	if (Items.Num() == HoardShown) return;
	HoardShown = Items.Num();
	for (UStaticMeshComponent* C : HoardItems) if (C) C->DestroyComponent();
	HoardItems.Reset();
	for (const DragonHoard::FItem& I : Items)
	{
		UStaticMesh* Mesh = DragonHoard::MeshFor(I.Shape);
		if (!Mesh || SocketsM.Num() == 0) continue;
		FVector At = SocketsM[FMath::Min(I.Socket, SocketsM.Num() - 1)];
		if (I.Socket >= SocketsM.Num())
		{
			// Past the eighth: on the floor in front of the shelf, in a row.
			const FVector Out = FRotator(0.f, OpenYawDeg, 0.f).RotateVector(FVector(1.2, 0.0, 0.0));
			At = FVector(ShelfM.X, ShelfM.Y, OriginM.Z + 0.05) + Out + FRotator(0.f, OpenYawDeg, 0.f).RotateVector(FVector(0.0, 0.45 * (I.Socket - SocketsM.Num()), 0.0));
		}
		UStaticMeshComponent* C = NewObject<UStaticMeshComponent>(this, NAME_None, RF_Transient);
		C->SetStaticMesh(Mesh);
		C->SetMobility(EComponentMobility::Movable);
		C->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		C->SetupAttachment(RootComponent);
		C->SetWorldLocationAndRotation(At * M, FRotator(0.f, OpenYawDeg + 37.f * I.Socket, 0.f));
		C->RegisterComponent();
		HoardItems.Add(C);
	}
	if (Items.Num()) UE_LOG(LogDragon, Display, TEXT("[Lair] %s: %d keepsakes on the Hoard shelf"), *LairId.ToString(), HoardItems.Num());
}

bool ADragonLair::Rest(bool bForce)
{
	ADragonPawn* P = GetPawn();
	if (!P) return false;
	if (!bForce && FVector::Dist2D(P->GetPosM(), BedM) > DragonCore::Lair::BedReachM) return false;
	ADragonSky* Sky = ADragonSky::Get(this);
	const float Now = Sky ? Sky->Hours : 12.f;
	double Wake = 0.0;
	const float Hours = (float)DragonCore::Lair::SleepHours(Now, &Wake);
	UDragonNeedsComponent* N = P->GetNeeds();
	const float Wear0 = N ? N->GetWeariness01() * 100.f : 0.f;
	P->BeginSleep(4.f);
	UDragonHuntSubsystem::AdvanceClock(this, Hours);
	if (N) N->OnSlept(Hours);
	if (UDragonRestraintComponent* R = P->GetRestraint()) R->AfterCollapse();
	const DragonCore::Lair::LairDef* Def = DragonCore::Lair::Find(DragonBridge::ToStd(LairId));
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if (WS) WS->AddFlag(TEXT("lair.slept"), 1);   // M5: the story's "first sleep" (IMPL_M5 §3.5)
	if (Def && Def->bClaimable && WS && WS->GetFlag(HomeFlag) != Def->FlagIndex)
	{
		WS->SetFlag(HomeFlag, Def->FlagIndex);
		UE_LOG(LogDragon, Display, TEXT("[Lair] %s is his now (lair.home=%d)"), *LairId.ToString(), Def->FlagIndex);
		HoardShown = -1;
		RefreshHoard();
	}
	bool bSaved = false;
	FString Why = TEXT("no save system");
	if (UDragonSaveSubsystem* Save = UDragonSaveSubsystem::Get(this))
	{
		if (!Save->IsSaveBlocked(&Why)) bSaved = Save->RequestSave(EDragonSaveKind::Rest, EDragonSaveReason::Rest);
	}
	const FString SaveNote = bSaved ? FString(TEXT("requested")) : FString::Printf(TEXT("not written (%s)"), *Why);
	UE_LOG(LogDragon, Display, TEXT("[Lair] slept %.1f h at %s: %.1fh -> %.1fh (%s), weariness %.0f -> %.0f; rest-save %s"), Hours, *LairId.ToString(), Now,
		Sky ? Sky->Hours : (float)Wake, Wake < 12.0 ? TEXT("dawn") : TEXT("dusk"), Wear0, N ? N->GetWeariness01() * 100.f : 0.f,
		*SaveNote);
	return true;
}

void ADragonLair::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	if (!bBuilt)
	{
		RetryS -= DeltaSeconds;
		if (RetryS > 0.f) return;
		RetryS = 1.f;
		bBuilt = Build();
		return;
	}
	HoardPollS -= DeltaSeconds;
	if (HoardPollS <= 0.f) { HoardPollS = 2.f; RefreshHoard(); }
	// The rest prompt: on the bed, on his feet and still.
	ADragonPawn* P = GetPawn();
	if (!P || SocketsM.Num() == 0) return;
	const bool bOnBed = P->IsGrounded() && !P->IsSwimming() && !P->IsSleeping() && FVector::Dist2D(P->GetPosM(), BedM) <= DragonCore::Lair::BedReachM
		&& FMath::Abs(P->GetWalkSpeed()) < 0.3f;
	if (!bOnBed) { HoldT = 0.f; return; }
	if (UDragonPromptBus* Bus = UDragonPromptBus::Get(this))
	{
		double Wake = 0.0;
		DragonCore::Lair::SleepHours(ADragonSky::Get(this) ? ADragonSky::Get(this)->Hours : 12.f, &Wake);
		Bus->PushText(TEXT("lair"), FText::FromString(Wake < 12.0 ? TEXT("Hold R to sleep until dawn") : TEXT("Hold R to sleep until dusk")), EDragonPromptPriority::Movement);
	}
	HoldT = P->IsInteractHeld() ? HoldT + DeltaSeconds : 0.f;
	if (HoldT >= DragonCore::Lair::HoldToSleepS) { HoldT = 0.f; Rest(); }
}
