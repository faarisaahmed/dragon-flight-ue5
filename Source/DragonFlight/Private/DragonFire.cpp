#include "DragonFire.h"
#include "DragonFlight.h"
#include "DragonCoreBridge.h"
#include "DragonFX.h"
#include "DragonPawn.h"
#include "DragonSky.h"
#include "DragonWorldStateSubsystem.h"
#include "DragonWorldSubsystem.h"
#include "Camera/PlayerCameraManager.h"
#include "Engine/GameInstance.h"
#include "Engine/World.h"
#include "HAL/PlatformTime.h"
#include "EngineUtils.h"
#include "GameFramework/PlayerController.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "Materials/MaterialInterface.h"
#include "ProceduralMeshComponent.h"

// The heather fire (DragonFire.h; Docs/Design/IMPL_M8.md §2).

namespace
{
	namespace Fi = DragonCore::Fire;
	constexpr double M = 100.0;

	uint32 Fire_Hash(uint32 X)
	{
		X ^= X >> 16; X *= 0x7feb352dU; X ^= X >> 15; X *= 0x846ca68bU; X ^= X >> 16;
		return X;
	}
	float Fire_Unit(uint32 Seed) { return (Fire_Hash(Seed) & 0xffffff) / float(0x1000000); }
	/** Smooth value noise in [-1, 1] on a unit lattice (the front's raggedness and its tongues; never FMath::FRand). */
	float Fire_Noise(double X, double Y, uint32 S)
	{
		const double Fx = FMath::FloorToDouble(X), Fy = FMath::FloorToDouble(Y);
		const int32 Ix = (int32)Fx, Iy = (int32)Fy;
		const float Tx = (float)(X - Fx), Ty = (float)(Y - Fy);
		const float Sx = Tx * Tx * (3.f - 2.f * Tx), Sy = Ty * Ty * (3.f - 2.f * Ty);
		auto H = [S](int32 A, int32 B) { return Fire_Unit(((uint32)A * 73856093u) ^ ((uint32)B * 19349663u) ^ (S * 83492791u)) * 2.f - 1.f; };
		return FMath::Lerp(FMath::Lerp(H(Ix, Iy), H(Ix + 1, Iy), Sx), FMath::Lerp(H(Ix, Iy + 1), H(Ix + 1, Iy + 1), Sx), Sy);
	}
	/** The front's raggedness: a displacement field over the ground (metres), shared by the flame line and the char sheet so
	 *  the black ends where the flames stand, and a corner is the same point from either edge. */
	FVector2D Fire_Disp(double X, double Y)
	{
		return FVector2D(X + 7.0 * Fire_Noise(X / 23.0, Y / 23.0, 11u) + 2.0 * Fire_Noise(X / 6.0, Y / 6.0, 13u),
			Y + 7.0 * Fire_Noise(X / 23.0, Y / 23.0, 17u) + 2.0 * Fire_Noise(X / 6.0, Y / 6.0, 19u));
	}
	const int32 Fire_Dx[4] = { 1, -1, 0, 0 }, Fire_Dy[4] = { 0, 0, 1, -1 };
	const TCHAR* Fire_GlowPath = TEXT("/Game/World/Materials/M_FxGlow.M_FxGlow");
	const TCHAR* Fire_SmokePath = TEXT("/Game/World/Materials/M_FxSmoke.M_FxSmoke");
}

ADragonHeatherFire::ADragonHeatherFire()
{
	PrimaryActorTick.bCanEverTick = true;
	RootComponent = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
}

ADragonHeatherFire* ADragonHeatherFire::Find(const UObject* WorldContext)
{
	UWorld* W = WorldContext ? WorldContext->GetWorld() : nullptr;
	if (!W) return nullptr;
	for (TActorIterator<ADragonHeatherFire> It(W); It; ++It) if (IsValid(*It)) return *It;
	return nullptr;
}

double ADragonHeatherFire::GroundM(double X, double Y) const
{
	const UGameInstance* GI = GetWorld() ? GetWorld()->GetGameInstance() : nullptr;
	const UDragonWorldSubsystem* W = GI ? GI->GetSubsystem<UDragonWorldSubsystem>() : nullptr;
	return W ? FMath::Max(0.0, W->HeightAt(X * M, Y * M) / M) : 0.0;
}

void ADragonHeatherFire::Setup(FName InId, const FVector2D& OriginM, int32 Nx, int32 Ny, float CellM, const TArray<float>& Fuel, const TArray<float>& Wet,
	const FVector2D& WatchM, const FVector2D& WindToMS)
{
	Id = InId;
	Fi::Params P;
	P.CellM = CellM;
	Grid.Init(OriginM.X, OriginM.Y, Nx, Ny, P);
	for (int32 j = 0; j < Ny; ++j)
		for (int32 i = 0; i < Nx; ++i)
		{
			const int32 k = j * Nx + i;
			Grid.SetCell(i, j, Fuel.IsValidIndex(k) ? Fuel[k] : 0.f, Wet.IsValidIndex(k) ? Wet[k] : 0.f);
		}
	Grid.Watch(WatchM.X, WatchM.Y);
	Env.WindX = WindToMS.X;
	Env.WindY = WindToMS.Y;
	bLit = false;
	bEnded = false;
	PeakBurning = 0;
	// a new fire: no front, no charred ground yet
	CharGlow.Init(-1.f, Grid.Num());
	CharPts.Reset();
	if (CharMesh) CharMesh->ClearAllMeshSections();
	FrontPts.Reset();
	Front.Reset();
	if (FrontMesh) FrontMesh->ClearAllMeshSections();
	SetActorLocation(FVector(OriginM.X + Nx * CellM * 0.5, OriginM.Y + Ny * CellM * 0.5, GroundM(OriginM.X + Nx * CellM * 0.5, OriginM.Y + Ny * CellM * 0.5)) * M);
	int32 Heath = 0;
	for (int32 k = 0; k < Grid.Num(); ++k) Heath += Grid.At(k).Fuel >= 0.9 ? 1 : 0;
	UE_LOG(LogDragon, Display, TEXT("[Fire] %s: a %dx%d grid of %.0f m cells at (%.0f, %.0f), %d of heather, wind to (%.1f, %.1f) m/s, the huts' cell at (%.0f, %.0f)"),
		*Id.ToString(), Nx, Ny, CellM, OriginM.X, OriginM.Y, Heath, Env.WindX, Env.WindY, WatchM.X, WatchM.Y);
}

bool ADragonHeatherFire::IgniteAt(const FVector& PosM, float Flame)
{
	const bool bOk = Grid.Ignite(PosM.X, PosM.Y, Flame);
	if (bOk)
	{
		bLit = true;
		bEnded = false;
		UE_LOG(LogDragon, Display, TEXT("[Fire] %s lit at (%.0f, %.0f): %d cell(s) burning"), *Id.ToString(), PosM.X, PosM.Y, Grid.CountBurning());
	}
	return bOk;
}

void ADragonHeatherFire::HandleEvents(const std::vector<Fi::Event>& Ev, bool bByHim)
{
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	for (const Fi::Event& E : Ev)
	{
		const DragonCore::Vec3 C = Grid.CellCentre(E.CellIndex);
		switch (E.What)
		{
		case Fi::Event::Kind::PutOut:
			if (bByHim)
			{
				if (WS) WS->AddFlag(FName(TEXT("fire.putout")), 1);
				UE_LOG(LogDragon, Display, TEXT("[Fire] he put out a cell at (%.0f, %.0f): %d still burning"), C.X, C.Y, Grid.CountBurning());
			}
			break;
		case Fi::Event::Kind::Reached:
			// nobody is hurt (STORY_BIBLE §2.1): the cutters are waiting at their huts with wet sacks and beat it out at the walls
			if (WS) WS->SetFlag(FName(TEXT("fire.roofs")), 1);
			UE_LOG(LogDragon, Display, TEXT("[Fire] the fire reached the turf-cutters' huts at (%.0f, %.0f): they beat it out at the walls with wet sacks; the roofs are scorched"), C.X, C.Y);
			break;
		default: break;
		}
	}
}

void ADragonHeatherFire::Tick(float DeltaSeconds)
{
	Super::Tick(DeltaSeconds);
	const double T0 = FPlatformTime::Seconds();
	const float Dt = FMath::Clamp(DeltaSeconds, 0.f, 0.5f);
	if (!bLit || Dt <= 0.f) { LastTickMs = 0.f; return; }
	if (const ADragonSky* Sky = ADragonSky::Get(this))
		Env.Rain01 = Sky->Weather == EDragonWeather::Storm ? 1.0 : Sky->Weather == EDragonWeather::Rain ? 0.6 : 0.0;
	std::vector<Fi::Event> Ev;
	if (!bFrozen) Grid.Tick(Dt, Env, &Ev);
	HandleEvents(Ev, false);
	// him: downwash and wet wings
	APlayerController* PC = GetWorld()->GetFirstPlayerController();
	if (const ADragonPawn* Pawn = PC ? Cast<ADragonPawn>(PC->GetPawn()) : nullptr)
	{
		const FVector P = Pawn->GetPosM();
		const double Agl = P.Z - GroundM(P.X, P.Y);
		const float Wet = Pawn->GetWet01();
		if (Wet > LastWet + 0.05f && Wet > 0.3f) WaterLoad = FMath::Max(WaterLoad, Wet);   // a fresh soak: one load of water
		LastWet = Wet;
		std::vector<Fi::Event> Mine;
		FVector WashC;
		const float Wash = Pawn->GetDownwash(WashC);
		if (Wash > 0.15f && Agl < 24.0) Grid.Smother(WashC.X, WashC.Y, 20.0, Wash, Dt, &Mine);
		if (WaterLoad > 0.02f && Agl < 30.0 && Grid.FlameAt(P.X, P.Y) > 0.0)
		{
			const float Spend = FMath::Min(WaterLoad, Dt * (Pawn->IsShaking() ? 1.2f : 0.45f));
			Grid.Douse(P.X, P.Y, 14.0, Spend, &Mine);
			WaterLoad -= Spend;
			// the spray coming off him, hissing into the flames
			if (ADragonFX* FX = ADragonFX::Get(this))
			{
				FDragonPuff S;
				S.Channel = 1;
				S.Kind = EDragonPuff::Spray;
				S.Pos = (P + FVector(0.0, 0.0, -1.0)) * M;
				S.Vel = FVector(FMath::FRandRange(-200.f, 200.f), FMath::FRandRange(-200.f, 200.f), -600.f);
				S.Gravity = 600.f;
				S.Life = 0.9f;
				S.Size0 = 120.f; S.Size1 = 420.f;
				S.Colour0 = S.Colour1 = FLinearColor(0.8f, 0.85f, 0.9f);
				S.Intensity = 0.5f;
				FX->Spawn(S);
			}
		}
		HandleEvents(Mine, true);
	}
	const int32 Burning = Grid.CountBurning();
	PeakBurning = FMath::Max(PeakBurning, Burning);
	UDragonWorldStateSubsystem* WS = UDragonWorldStateSubsystem::Get(this);
	if ((FlagT -= Dt) <= 0.f)
	{
		FlagT = 1.f;
		if (WS) WS->SetFlag(FName(TEXT("fire.burning")), Burning);
	}
	if ((LogT -= Dt) <= 0.f && Burning > 0)
	{
		LogT = 10.f;
		UE_LOG(LogDragon, Display, TEXT("[Fire] %s burning %d cells (peak %d), %d burnt, %d put out by him, flame max %.2f, his water %.2f"), *Id.ToString(), Burning, PeakBurning,
			Grid.CountBurnt(), Grid.GetPutOutCount(), Grid.MaxFlame(), WaterLoad);
	}
	if (Burning == 0 && !bEnded)
	{
		bEnded = true;
		const bool bHim = Grid.GetPutOutCount() > 0;
		if (WS)
		{
			WS->SetFlag(FName(TEXT("fire.burning")), 0);
			WS->SetFlag(FName(bHim ? TEXT("fire.out") : TEXT("fire.burntout")), 1);
		}
		UE_LOG(LogDragon, Display, TEXT("[Fire] %s out: %s (peak %d cells, %d burnt black, %d put out by him, the huts %s)"), *Id.ToString(),
			bHim ? TEXT("he put it out") : TEXT("it burned itself out"), PeakBurning, Grid.CountBurnt(), Grid.GetPutOutCount(),
			Grid.WatchedReached() ? TEXT("scorched") : TEXT("untouched"));
	}
	Draw(Dt);
	LastTickMs = (float)((FPlatformTime::Seconds() - T0) * 1000.0);
}

void ADragonHeatherFire::LogBurning() const
{
	FString Cells;
	for (int32 k = 0; k < Grid.Num(); ++k)
		if (Grid.At(k).S == Fi::CellState::Burning) { const DragonCore::Vec3 C = Grid.CellCentre(k); Cells += FString::Printf(TEXT(" (%.0f, %.0f) %.2f"), C.X, C.Y, Grid.At(k).Flame); }
	UE_LOG(LogDragon, Display, TEXT("[Fire] %s burning %d cells:%s; %d burnt"), *Id.ToString(), Grid.CountBurning(), *Cells, Grid.CountBurnt());
}

void ADragonHeatherFire::AutoplayPutOut()
{
	// The front first (the burning cells with the most unburnt heather next to them), with the game's own counters: a soaked
	// pass over each (Douse), then the downwash over what is left (Smother). Logged like his own.
	std::vector<Fi::Event> Ev;
	for (int32 Pass = 0; Pass < 64 && Grid.CountBurning() > 0; ++Pass)
		for (int32 k = 0; k < Grid.Num(); ++k)
		{
			if (Grid.At(k).S != Fi::CellState::Burning) continue;
			const DragonCore::Vec3 C = Grid.CellCentre(k);
			Grid.Douse(C.X, C.Y, 10.0, 0.3, &Ev);
			Grid.Smother(C.X, C.Y, 20.0, 1.0, 0.5, &Ev);
		}
	HandleEvents(Ev, true);
	UE_LOG(LogDragon, Display, TEXT("[Fire] autoplay: he worked the front (%d cells put out, %d burning)"), Grid.GetPutOutCount(), Grid.CountBurning());
}

const TArray<FVector>& ADragonHeatherFire::FrontEdge(int32 K, int32 E)
{
	if (const TArray<FVector>* Got = FrontPts.Find(K * 4 + E)) return *Got;
	// pairs per point: the front on the ground, and the ground 16 m back into the burning cell (the smoulder band's far side)
	const double Cell = Grid.GetParams().CellM;
	const DragonCore::Vec3 C = Grid.CellCentre(K);
	const FVector2D Mid(C.X + Fire_Dx[E] * Cell * 0.5, C.Y + Fire_Dy[E] * Cell * 0.5);
	const FVector2D Along(-Fire_Dy[E], Fire_Dx[E]);
	const FVector In(-Fire_Dx[E], -Fire_Dy[E], 0.0);
	constexpr int32 N = 32;   // 2 m apart
	TArray<FVector> P;
	P.Reserve((N + 1) * 2);
	for (int32 n = 0; n <= N; ++n)
	{
		const FVector2D Q = Mid + Along * Cell * (n / double(N) - 0.5);
		// the displacement is a field over the ground, so a corner is the same point from either edge: the line stays joined
		const FVector2D D = Fire_Disp(Q.X, Q.Y);
		const double X = D.X, Y = D.Y;
		P.Add(FVector(X, Y, GroundM(X, Y)));
		const double Bx = X + In.X * 16.0, By = Y + In.Y * 16.0;
		P.Add(FVector(Bx, By, GroundM(Bx, By)));
	}
	return FrontPts.Add(K * 4 + E, MoveTemp(P));
}

void ADragonHeatherFire::DrawFront(bool bNight)
{
	Front.Reset();
	const int32 Nx = Grid.GetNx(), Ny = Grid.GetNy();
	for (int32 k = 0; k < Grid.Num(); ++k)
	{
		if (Grid.At(k).S != Fi::CellState::Burning) continue;
		const int32 Ix = k % Nx, Iy = k / Nx;
		for (int32 e = 0; e < 4; ++e)
		{
			const int32 Jx = Ix + Fire_Dx[e], Jy = Iy + Fire_Dy[e];
			if (Jx < 0 || Jy < 0 || Jx >= Nx || Jy >= Ny) continue;
			const Fi::Cell& Nb = Grid.At(Grid.Index(Jx, Jy));
			if (Nb.S == Fi::CellState::Unburnt && Nb.Fuel > 0.02) Front.Add(FIntPoint(k, e));
		}
	}
	if (!FrontMesh)
	{
		UMaterialInterface* Glow = LoadObject<UMaterialInterface>(nullptr, Fire_GlowPath);
		if (!Glow) return;
		FrontMesh = NewObject<UProceduralMeshComponent>(this, NAME_None, RF_Transient);
		FrontMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		FrontMesh->SetCastShadow(false);
		FrontMesh->bUseAsyncCooking = false;
		FrontMesh->bAffectDistanceFieldLighting = false;
		FrontMesh->SetReceivesDecals(false);
		FrontMesh->SetupAttachment(RootComponent);
		FrontMesh->RegisterComponent();
		FrontMIDs.Reset();
		for (int32 s = 0; s < 3; ++s)
		{
			UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Glow, this);
			MID->SetScalarParameterValue(TEXT("Seed"), 0.31f + 0.27f * s);
			MID->SetScalarParameterValue(TEXT("Fade"), 1.f);
			FrontMIDs.Add(MID);
		}
	}
	// the flame curtain hot orange-gold, the burning line deeper, the smoulder band a dull red (additive, so brighter at night)
	const FLinearColor Cols[3] = { FLinearColor(1.f, 0.5f, 0.15f) * (bNight ? 2.4f : 3.6f), FLinearColor(1.f, 0.36f, 0.07f) * (bNight ? 2.0f : 3.0f),
		FLinearColor(0.9f, 0.16f, 0.03f) * (bNight ? 0.8f : 0.6f) };
	for (int32 s = 0; s < 3; ++s)
		if (FrontMIDs.IsValidIndex(s) && FrontMIDs[s])
		{
			FrontMIDs[s]->SetVectorParameterValue(TEXT("Colour"), Cols[s]);
			FrontMIDs[s]->SetScalarParameterValue(TEXT("Age"), Clock * (s == 0 ? 0.35f : 0.08f));
		}
	const FVector Org = GetActorLocation();
	const FVector2D Wv(Env.WindX, Env.WindY);
	const double Ws = Wv.Size();
	const FVector2D Wd = Ws > 0.1 ? Wv / Ws : FVector2D::ZeroVector;
	const float WindK = (float)FMath::Min(1.0, Ws / 7.0);
	TArray<FVector> V[3];
	TArray<int32> T[3];
	TArray<FVector2D> UV[3];
	const uint32 Tick8 = (uint32)(Clock * 8.f);
	for (const FIntPoint& FE : Front)
	{
		const Fi::Cell& C = Grid.At(FE.X);
		const int32 e = FE.Y;
		const FVector Nrm(Fire_Dx[e], Fire_Dy[e], 0.0);
		// +1 where the front faces downwind (the head of the fire: tall, leaning out over the heather), -1 its back (low)
		const float Al = (float)(Nrm.X * Wd.X + Nrm.Y * Wd.Y) * WindK;
		const float Hed = (Al >= 0.f ? 4.5f + 8.f * Al : 4.5f + 3.f * Al) * (0.45f + 0.55f * (float)C.Flame);
		const float Lean = 0.25f + 0.45f * FMath::Max(0.f, Al);
		const FVector LeanV(Wd.X * Lean + Nrm.X * 0.12, Wd.Y * Lean + Nrm.Y * 0.12, 0.0);
		const float BandW = 3.f + 2.5f * FMath::Max(0.f, Al);
		const TArray<FVector>& P = FrontEdge(FE.X, e);
		const int32 Np = P.Num() / 2;
		for (int32 n = 0; n < Np; ++n)
		{
			const FVector& G = P[n * 2];
			const FVector& Gb = P[n * 2 + 1];
			// tongues: each point its own height (a jagged crown, re-drawn ~8 times a second), under a swell that moves through
			// the heather with the wind
			const float Nz = Fire_Noise(G.X * 0.17 - Clock * 0.6 * Wd.X, G.Y * 0.17 - Clock * 0.6 * Wd.Y, 23u);
			const float Crest = 0.22f + 0.78f * FMath::Pow(Fire_Unit((uint32)(n * 31 + FE.X * 7 + e) * 2654435761u + Tick8 * 977u), 0.8f);
			const float H = FMath::Max(0.4f, Hed * (0.6f + 0.4f * Nz) * Crest);
			const int32 B0 = V[0].Num();
			V[0].Add((G + FVector(0.0, 0.0, -0.3)) * M - Org);
			V[0].Add((G + FVector(0.0, 0.0, H) + LeanV * H) * M - Org);
			UV[0].Add(FVector2D(0.5, 0.5)); UV[0].Add(FVector2D(0.5, 1.0));
			// the burning line on the ground, across the front
			V[1].Add((G + Nrm * (BandW * 0.5) + FVector(0.0, 0.0, 0.5)) * M - Org);
			V[1].Add((G - Nrm * (BandW * 0.5) + FVector(0.0, 0.0, 0.5)) * M - Org);
			UV[1].Add(FVector2D(0.5, 0.0)); UV[1].Add(FVector2D(0.5, 1.0));
			// the smouldering band behind it, brightest at the front
			V[2].Add((G - Nrm * 1.0 + FVector(0.0, 0.0, 0.6)) * M - Org);
			V[2].Add((Gb + FVector(0.0, 0.0, 0.6)) * M - Org);
			UV[2].Add(FVector2D(0.5, 0.5)); UV[2].Add(FVector2D(0.5, 1.0));
			if (n > 0)
				for (int32 s = 0; s < 3; ++s) T[s].Append({ B0 - 2, B0 - 1, B0, B0 - 1, B0 + 1, B0 });
		}
	}
	for (int32 s = 0; s < 3; ++s)
	{
		if (T[s].Num() == 0) { FrontMesh->ClearMeshSection(s); continue; }
		FrontMesh->CreateMeshSection_LinearColor(s, V[s], T[s], TArray<FVector>(), UV[s], TArray<FLinearColor>(), TArray<FProcMeshTangent>(), false);
		if (FrontMIDs.IsValidIndex(s)) FrontMesh->SetMaterial(s, FrontMIDs[s]);
	}
}

void ADragonHeatherFire::DrawChar(float Dt)
{
	if (CharGlow.Num() != Grid.Num()) CharGlow.Init(-1.f, Grid.Num());
	bool bNewChar = false;
	for (int32 k = 0; k < Grid.Num(); ++k)
	{
		const Fi::Cell& C = Grid.At(k);
		if (C.S == Fi::CellState::Unburnt && CharGlow[k] < 0.f) continue;
		if (CharGlow[k] < 0.f) bNewChar = true;
		// embers glow under the flames and cool once the cell is burnt (fast if it was doused)
		if (C.S == Fi::CellState::Burning) CharGlow[k] = 0.4f + 0.6f * (float)C.Flame;
		else CharGlow[k] = FMath::Max(0.f, CharGlow[k]) * FMath::Exp(-Dt / (C.S == Fi::CellState::Burnt ? 30.f : 4.f));
	}
	if (bNewChar) BuildChar();
}

void ADragonHeatherFire::BuildChar()
{
	if (!CharMesh)
	{
		UMaterialInterface* Smoke = LoadObject<UMaterialInterface>(nullptr, Fire_SmokePath);
		if (!Smoke) return;
		CharMesh = NewObject<UProceduralMeshComponent>(this, NAME_None, RF_Transient);
		CharMesh->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		CharMesh->SetCastShadow(false);
		CharMesh->bUseAsyncCooking = false;
		CharMesh->bAffectDistanceFieldLighting = false;
		CharMesh->SetReceivesDecals(false);
		CharMesh->SetTranslucentSortPriority(-1);   // under the flames and the smoke
		CharMesh->SetupAttachment(RootComponent);
		CharMesh->RegisterComponent();
		CharSheetMIDs.Reset();
		for (int32 s = 0; s < 4; ++s)
		{
			// burnt heather: black stems and peat, a little grey ash (the smoke sprite's own shading)
			UMaterialInstanceDynamic* MID = UMaterialInstanceDynamic::Create(Smoke, this);
			// (the sprite's colour is a screen value: 0.022 is charcoal grey, and Fade 1.8 makes it near opaque but for its holes)
			MID->SetVectorParameterValue(TEXT("Colour"), FLinearColor(0.022f, 0.02f, 0.018f));
			MID->SetScalarParameterValue(TEXT("Fade"), 1.8f);
			MID->SetScalarParameterValue(TEXT("Seed"), 0.13f + 0.41f * s);
			MID->SetScalarParameterValue(TEXT("Age"), 0.f);
			CharSheetMIDs.Add(MID);
		}
	}
	const double Cell = Grid.GetParams().CellM;
	const FVector Org = GetActorLocation();
	TArray<FVector> V[4];
	TArray<int32> T[4];
	TArray<FVector2D> UV[4];
	constexpr int32 G = 16;   // 4 m apart
	for (int32 k = 0; k < Grid.Num(); ++k)
	{
		if (!CharGlow.IsValidIndex(k) || CharGlow[k] < 0.f) continue;
		TArray<FVector>* P = CharPts.Find(k);
		if (!P)
		{
			// the cell's square, its points moved by the front's own displacement field (so its edge is where the flame line
			// stood, and it meets its burnt neighbours' exactly), draped 1.2 m over the ground
			TArray<FVector> Q;
			const DragonCore::Vec3 Ce = Grid.CellCentre(k);
			for (int32 j = 0; j <= G; ++j)
				for (int32 i = 0; i <= G; ++i)
				{
					const FVector2D D = Fire_Disp(Ce.X + (i / double(G) - 0.5) * Cell, Ce.Y + (j / double(G) - 0.5) * Cell);
					Q.Add(FVector(D.X, D.Y, GroundM(D.X, D.Y) + 1.2));
				}
			P = &CharPts.Add(k, MoveTemp(Q));
		}
		// two layers with different noise (seed and orientation), so their holes seldom meet: charcoal, mottled
		const uint32 H = Fire_Hash((uint32)k * 2246822519u + 7u);
		for (int32 Layer = 0; Layer < 2; ++Layer)
		{
		const int32 s = (int32)((H + (uint32)Layer * 2u) & 3u);
		const uint32 Var = ((H >> 2) + (uint32)Layer * 3u) & 7u;
		const int32 B = V[s].Num();
		for (int32 j = 0; j <= G; ++j)
			for (int32 i = 0; i <= G; ++i)
			{
				V[s].Add(((*P)[j * (G + 1) + i] + FVector(0.0, 0.0, 0.15 * Layer)) * M - Org);
				// the middle of the smoke sprite (inside its radial falloff): opaque but for the noise's ragged holes - burnt
				// patchily, as heather burns
				double U = i / double(G), W = j / double(G);
				if (Var & 1u) Swap(U, W);
				if (Var & 2u) U = 1.0 - U;
				if (Var & 4u) W = 1.0 - W;
				UV[s].Add(FVector2D(0.38 + 0.24 * U, 0.38 + 0.24 * W));
			}
		for (int32 j = 0; j < G; ++j)
			for (int32 i = 0; i < G; ++i)
			{
				// not down a cliff (a cell on the ledge): skip the steep quads
				const int32 A = j * (G + 1) + i;
				const double Z0 = (*P)[A].Z, Z1 = (*P)[A + 1].Z, Z2 = (*P)[A + G + 1].Z, Z3 = (*P)[A + G + 2].Z;
				if (FMath::Max(FMath::Max(Z0, Z1), FMath::Max(Z2, Z3)) - FMath::Min(FMath::Min(Z0, Z1), FMath::Min(Z2, Z3)) > 5.0) continue;
				T[s].Append({ B + A, B + A + G + 1, B + A + 1, B + A + 1, B + A + G + 1, B + A + G + 2 });
			}
		}
	}
	for (int32 s = 0; s < 4; ++s)
	{
		if (T[s].Num() == 0) { CharMesh->ClearMeshSection(s); continue; }
		CharMesh->CreateMeshSection_LinearColor(s, V[s], T[s], TArray<FVector>(), UV[s], TArray<FLinearColor>(), TArray<FProcMeshTangent>(), false);
		if (CharSheetMIDs.IsValidIndex(s)) CharMesh->SetMaterial(s, CharSheetMIDs[s]);
	}
}

void ADragonHeatherFire::Draw(float Dt)
{
	ADragonFX* FX = ADragonFX::Get(this);
	if (!FX) return;
	const int32 Burning = Grid.CountBurning();
	// a heather fire is the hunt channel's biggest user while it burns (the hunt's own fires are far off): more room for it
	FX->MaxHuntPuffs = Burning > 0 ? 540 : 300;
	Clock += Dt;
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	const FVector Cam = PC && PC->PlayerCameraManager ? PC->PlayerCameraManager->GetCameraLocation() / M : FVector::ZeroVector;
	const bool bNight = ADragonSky::Get(this) && ADragonSky::Get(this)->IsNight();
	const bool bNear = FVector::Dist2D(Cam, GetActorLocation() / M) < 3500.0;
	// the front: a ragged curtain of flame along the edges between burning and unburnt cells, rebuilt ~12 times a second
	if ((FrontT -= Dt) <= 0.f)
	{
		FrontT = 0.08f;
		if (bNear && Burning > 0) DrawFront(bNight);
		else if (FrontMesh) { FrontMesh->ClearAllMeshSections(); Front.Reset(); }
	}
	// the charred ground and its embers
	if ((CharT += Dt) >= 0.25f) { DrawChar(CharT); CharT = 0.f; }
	// near: sprites along the front - a few tall tongues, sparks off the burning line, smoke lit orange at its base and the
	// grey column leaning downwind - a handful a step, so the hunt channel's budget holds
	if ((DrawT -= Dt) <= 0.f && bNear && Front.Num() > 0)
	{
		DrawT = 0.2f;
		const FVector2D Wv(Env.WindX, Env.WindY);
		const uint32 Base = (uint32)(DrawCursor++) * 7919u + (uint32)(GFrameCounter & 0xffff) * 131u;
		auto U = [Base](uint32 i) { return Fire_Unit(Base + i * 2654435761u); };
		// a random point on the front: (point, outward normal, flame)
		auto Pick = [&](uint32 i, FVector& OutG, FVector& OutN, float& OutFlame)
		{
			const FIntPoint FE = Front[FMath::Min(Front.Num() - 1, (int32)(U(i) * Front.Num()))];
			const TArray<FVector>& P = FrontEdge(FE.X, FE.Y);
			const int32 Np = P.Num() / 2;
			OutG = P[FMath::Min(Np - 1, (int32)(U(i + 1) * Np)) * 2];
			OutN = FVector(Fire_Dx[FE.Y], Fire_Dy[FE.Y], 0.0);
			OutFlame = (float)Grid.At(FE.X).Flame;
		};
		uint32 r = 0;
		for (int32 f = 0; f < 5; ++f, r += 4)
		{
			FVector G, N; float Fl;
			Pick(r, G, N, Fl);
			FDragonPuff F;
			F.Channel = 1;
			F.Kind = EDragonPuff::Glow;
			F.Pos = (G + FVector(0.0, 0.0, 1.0)) * M;
			F.Vel = FVector(Wv.X * 40.0, Wv.Y * 40.0, 220.0 + 160.0 * Fl);
			F.Stretch = 1.4f;
			F.Buoyancy = 40.f;
			F.Life = 0.45f + 0.25f * U(r + 2);
			F.Size0 = 300.f + 350.f * Fl; F.Size1 = 80.f;
			F.Colour0 = FLinearColor(1.f, 0.55f, 0.18f) * (bNight ? 2.2f : 3.2f);
			F.Colour1 = FLinearColor(0.85f, 0.22f, 0.05f) * 0.9f;
			F.Intensity = 0.8f;
			F.FadeIn = 0.15f;
			FX->Spawn(F);
		}
		for (int32 f = 0; f < 8; ++f, r += 4)
		{
			// sparks thrown up off the burning line, carried downwind
			FVector G, N; float Fl;
			Pick(r, G, N, Fl);
			FDragonPuff S;
			S.Channel = 1;
			S.Kind = EDragonPuff::Glow;
			S.Pos = (G - N * (2.0 + 6.0 * U(r + 2)) + FVector(0.0, 0.0, 1.5)) * M;
			S.Vel = FVector(Wv.X * 60.0 + (U(r + 3) - 0.5) * 300.0, Wv.Y * 60.0 + (U(r + 2) - 0.5) * 300.0, 300.0 + 400.0 * U(r + 3));
			S.Buoyancy = 60.f;
			S.Drag = 0.4f;
			S.Stretch = 0.03f;
			S.Life = 1.4f + 1.2f * U(r + 1);
			S.Size0 = 45.f; S.Size1 = 15.f;
			S.Colour0 = FLinearColor(1.f, 0.6f, 0.2f) * 7.f;
			S.Colour1 = FLinearColor(1.f, 0.25f, 0.04f) * 2.f;
			S.FadeIn = 0.05f;
			FX->Spawn(S);
		}
		for (int32 f = 0; f < 8; ++f, r += 4)
		{
			// embers lying in the just-burned band behind the line: specks of orange that brighten and die
			FVector G, N; float Fl;
			Pick(r, G, N, Fl);
			const FVector2D Sd(U(r + 2) - 0.5, U(r + 3) - 0.5);
			const FVector At = G - N * (3.0 + 13.0 * U(r + 1)) + FVector(Sd.X * 4.0, Sd.Y * 4.0, 0.0);
			FDragonPuff E;
			E.Channel = 1;
			E.Kind = EDragonPuff::Glow;
			E.Pos = FVector(At.X, At.Y, GroundM(At.X, At.Y) + 0.4) * M;
			E.Life = 1.0f + 1.0f * U(r + 2);
			E.Size0 = 90.f + 120.f * U(r + 3); E.Size1 = E.Size0 * 0.6f;
			E.Colour0 = FLinearColor(1.f, 0.42f, 0.08f) * (bNight ? 3.f : 4.f);
			E.Colour1 = FLinearColor(0.7f, 0.1f, 0.02f) * 1.2f;
			E.FadeIn = 0.3f;
			FX->Spawn(E);
		}
		for (int32 f = 0; f < 6; ++f, r += 4)
		{
			FVector G, N; float Fl;
			Pick(r, G, N, Fl);
			const float Wet = (float)Grid.At(Front[FMath::Min(Front.Num() - 1, (int32)(U(r) * Front.Num()))].X).Wet;
			{
				// the column: dense and dark brown-grey off dry heather, whiter where it is wet; rising and leaning downwind
				FDragonPuff S;
				S.Channel = 1;
				S.Kind = EDragonPuff::Smoke;
				S.Pos = (G - N * 3.0 + FVector(0.0, 0.0, 3.0)) * M;
				S.Vel = FVector(Wv.X * 55.0, Wv.Y * 55.0, 260.0);
				S.Buoyancy = 35.f;
				S.Drag = 0.12f;
				S.Life = 10.f;
				S.Size0 = 1000.f; S.Size1 = 7500.f;
				S.Colour0 = FMath::Lerp(FLinearColor(0.3f, 0.27f, 0.24f), FLinearColor(0.62f, 0.62f, 0.6f), Wet);
				S.Colour1 = FLinearColor(0.46f, 0.45f, 0.43f);
				S.Intensity = 0.55f;
				S.Spin = U(r + 3) - 0.5f;
				FX->Spawn(S);
			}
			if (f < 3)
			{
				// its base, lit orange from the flames under it
				FDragonPuff B;
				B.Channel = 1;
				B.Kind = EDragonPuff::Smoke;
				B.Pos = (G - N * 2.0 + FVector(0.0, 0.0, 2.5 + 2.0 * U(r + 2))) * M;
				B.Vel = FVector(Wv.X * 45.0, Wv.Y * 45.0, 200.0);
				B.Buoyancy = 30.f;
				B.Life = 2.6f;
				B.Size0 = 600.f; B.Size1 = 1500.f;
				B.Colour0 = FLinearColor(1.5f, 0.74f, 0.36f) * (bNight ? 1.4f : 1.f);
				B.Colour1 = FLinearColor(0.7f, 0.47f, 0.32f);
				B.Intensity = 0.5f;
				B.FadeIn = 0.2f;
				B.Spin = U(r + 1) - 0.5f;
				FX->Spawn(B);
			}
		}
		{
			// the flames' light on the smoke and heather round them
			FVector G, N; float Fl;
			Pick(r, G, N, Fl);
			FDragonPuff Gl;
			Gl.Channel = 1;
			Gl.Kind = EDragonPuff::Glow;
			Gl.Pos = (G + FVector(0.0, 0.0, 4.0)) * M;
			Gl.Life = 0.6f;
			Gl.Size0 = Gl.Size1 = 1800.f * (0.5f + 0.5f * Fl);
			Gl.Colour0 = Gl.Colour1 = FLinearColor(1.f, 0.35f, 0.08f) * (bNight ? 0.8f : 0.35f);
			Gl.Intensity = 0.5f;
			Gl.FadeIn = 0.3f;
			FX->Spawn(Gl);
		}
	}
	// far: one glow (and a smoke column by day) over the fire's middle, so the fire reads across the sound
	if ((FarT -= Dt) <= 0.f && Burning > 0)
	{
		FarT = 0.4f;
		double Sx = 0.0, Sy = 0.0;
		int32 Nb = 0;
		for (int32 k = 0; k < Grid.Num(); ++k)
			if (Grid.At(k).S == Fi::CellState::Burning) { const DragonCore::Vec3 C = Grid.CellCentre(k); Sx += C.X; Sy += C.Y; ++Nb; }
		const FVector Mid(Sx / Nb, Sy / Nb, 0.0);
		const double D = FVector::Dist2D(Cam, Mid);
		if (D > 1200.0 && D < 15000.0)
		{
			FDragonPuff G;
			G.Channel = 1;
			G.Kind = EDragonPuff::Glow;
			G.Pos = (FVector(Mid.X, Mid.Y, GroundM(Mid.X, Mid.Y)) + FVector(0.0, 0.0, 4.0)) * M;
			G.Life = 0.8f;
			G.Size0 = G.Size1 = (float)FMath::Max(1500.0, D * 1.2) * FMath::Min(1.f, 0.4f + Nb * 0.05f);
			G.Colour0 = FLinearColor(1.f, 0.4f, 0.1f) * 2.5f;
			G.Colour1 = FLinearColor(0.9f, 0.25f, 0.05f) * 1.5f;
			G.FadeIn = 0.2f;
			FX->Spawn(G);
		}
	}
}
