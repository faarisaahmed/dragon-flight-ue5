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

void ADragonHeatherFire::Draw(float Dt)
{
	ADragonFX* FX = ADragonFX::Get(this);
	if (!FX) return;
	// a heather fire is the hunt channel's biggest user while it burns (the hunt's own fires are far off): more room for it
	FX->MaxHuntPuffs = Grid.CountBurning() > 0 ? 480 : 300;
	const APlayerController* PC = GetWorld()->GetFirstPlayerController();
	const FVector Cam = PC && PC->PlayerCameraManager ? PC->PlayerCameraManager->GetCameraLocation() / M : FVector::ZeroVector;
	const bool bNight = ADragonSky::Get(this) && ADragonSky::Get(this)->IsNight();
	const double Cell = Grid.GetParams().CellM;
	// near: flames and smoke over the burning cells, a few cells a step (round robin) so the hunt channel's budget holds
	if ((DrawT -= Dt) <= 0.f)
	{
		DrawT = 0.2f;
		int32 Drawn = 0;
		const int32 N = Grid.Num();
		for (int32 s = 0; s < N && Drawn < 10; ++s)
		{
			const int32 k = (DrawCursor + s) % N;
			const Fi::Cell& C = Grid.At(k);
			if (C.S != Fi::CellState::Burning) continue;
			const DragonCore::Vec3 Ce = Grid.CellCentre(k);
			if (FVector::Dist2D(Cam, FVector(Ce.X, Ce.Y, 0.0)) > 2500.0) continue;
			++Drawn;
			const uint32 Seed = (uint32)k * 7919u + (uint32)(GFrameCounter & 0xffff);
			// the flame front: the cell's edges that face unburnt heather (a ragged line of tongues along each), a few
			// tongues scattered over the rest of the burning patch
			const int32 Ix = k % Grid.GetNx(), Iy = k / Grid.GetNx();
			int32 Edges[4];
			int32 NE = 0;
			static const int32 Dx[4] = { 1, -1, 0, 0 }, Dy[4] = { 0, 0, 1, -1 };
			for (int32 e = 0; e < 4; ++e)
			{
				const int32 Jx = Ix + Dx[e], Jy = Iy + Dy[e];
				if (Jx < 0 || Jy < 0 || Jx >= Grid.GetNx() || Jy >= Grid.GetNy()) continue;
				const Fi::Cell& Nb = Grid.At(Grid.Index(Jx, Jy));
				if (Nb.S == Fi::CellState::Unburnt && Nb.Fuel > 0.02) Edges[NE++] = e;
			}
			for (int32 f = 0; f < 12; ++f)
			{
				const double U = Fire_Unit(Seed + f * 3) - 0.5, V = Fire_Unit(Seed + f * 3 + 1) - 0.5;
				double X, Y;
				if (NE > 0 && f < 9)
				{
					const int32 e = Edges[f % NE];
					const double Along = U * Cell * 0.95, In = 0.5 * Cell - 3.0 - FMath::Abs(V) * 10.0;
					X = Ce.X + (Dx[e] ? Dx[e] * In : Along);
					Y = Ce.Y + (Dy[e] ? Dy[e] * In : Along);
				}
				else
				{
					X = Ce.X + U * Cell * 0.9;
					Y = Ce.Y + V * Cell * 0.9;
				}
				const FVector G(X, Y, GroundM(X, Y));
				FDragonPuff F;
				F.Channel = 1;
				F.Kind = EDragonPuff::Glow;
				F.Pos = (G + FVector(0.0, 0.0, 0.8)) * M;
				// a tongue of flame: narrow, drawn out along its rise (Stretch), leaning with the wind
				F.Vel = FVector(Env.WindX * 30.0, Env.WindY * 30.0, 140.0 + 120.0 * C.Flame);
				F.Stretch = 1.6f;
				F.Buoyancy = 30.f;
				F.Life = 0.4f + 0.25f * Fire_Unit(Seed + f * 3 + 2);
				F.Size0 = 240.f + 300.f * (float)C.Flame; F.Size1 = 60.f;
				F.Colour0 = FLinearColor(1.f, 0.5f, 0.16f) * (bNight ? 2.2f : 3.2f);
				F.Colour1 = FLinearColor(0.85f, 0.22f, 0.05f) * 0.9f;
				F.Intensity = 0.8f;
				F.FadeIn = 0.15f;
				FX->Spawn(F);
			}
			{
				// the burning patch's own glow on the heather under the flames
				FDragonPuff Gl;
				Gl.Channel = 1;
				Gl.Kind = EDragonPuff::Glow;
				Gl.Pos = (FVector(Ce.X, Ce.Y, GroundM(Ce.X, Ce.Y)) + FVector(0.0, 0.0, 1.5)) * M;
				Gl.Life = 0.45f;
				Gl.Size0 = Gl.Size1 = 2600.f * (0.5f + 0.5f * (float)C.Flame);
				Gl.Colour0 = Gl.Colour1 = FLinearColor(1.f, 0.32f, 0.07f) * (bNight ? 0.9f : 0.55f);
				Gl.Intensity = 0.5f;
				Gl.FadeIn = 0.3f;
				FX->Spawn(Gl);
			}
			if (((uint32)k + (uint32)DrawCursor) % 3u != 0u) continue;   // smoke from a third of them each step (the hunt channel's budget)
			FDragonPuff S;
			S.Channel = 1;
			S.Kind = EDragonPuff::Smoke;
			S.Pos = (FVector(Ce.X, Ce.Y, GroundM(Ce.X, Ce.Y)) + FVector(0.0, 0.0, 2.0)) * M;
			S.Vel = FVector(Env.WindX * 70.0, Env.WindY * 70.0, 220.0);
			S.Buoyancy = 40.f;
			S.Drag = 0.1f;
			S.Life = 14.f;
			S.Size0 = 1600.f; S.Size1 = 9000.f;
			// heather smoke: thick and grey-white near the front, dirtier where it is wet
			const float Wet = (float)C.Wet;
			S.Colour0 = FMath::Lerp(FLinearColor(0.22f, 0.2f, 0.18f), FLinearColor(0.6f, 0.6f, 0.58f), Wet);
			S.Colour1 = FLinearColor(0.45f, 0.44f, 0.42f);
			S.Intensity = 0.5f;
			FX->Spawn(S);
		}
		DrawCursor = (DrawCursor + 7) % FMath::Max(1, N);
	}
	// far: one glow (and a smoke column by day) over the fire's middle, so the fire reads across the sound
	if ((FarT -= Dt) <= 0.f && Grid.CountBurning() > 0)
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
