#include "DragonHuntSubsystem.h"
#include "DragonFlight.h"
#include "DragonPawn.h"

// Spoor (SYS_Hunters §3.5): the ring buffer trackers will read in H2. M2 only lays it, so the cost and
// the data exist before anything depends on them; nothing reads it yet.
//   - grounded (on his feet, not swimming): a track point every 4 m, on the ground under him;
//   - take-offs and landings: one strong "pad" point (Kind 1) where his feet left or met the ground;
//   - flying or swimming: nothing.

namespace
{
	constexpr int32 HuntSpoor_Size = 2048;
	constexpr double HuntSpoor_StepM = 4.0;
	enum : uint8 { HuntSpoor_Track = 0, HuntSpoor_Pad = 1 };
}

void UDragonHuntSubsystem::TickSpoor(float Dt)
{
	if (Spoor.Num() != HuntSpoor_Size) return;   // sized once in Initialize; never grows (no per-frame allocation)
	const ADragonPawn* Pawn = PawnRef.Get();
	if (!Pawn) return;

	auto Lay = [this](const FVector& AtM, uint8 Kind, float Strength)
	{
		FSpoorPoint& S = Spoor[SpoorHead];
		S.PosM = AtM;
		S.Time = Clock;
		S.Kind = Kind;
		S.Strength = Strength;
		SpoorHead = (SpoorHead + 1) % HuntSpoor_Size;
		LastSpoorM = AtM;
	};

	const bool bOnFeet = Pawn->IsGrounded() && !Pawn->IsSwimming() && !Pawn->IsCaptive();
	// A wet dragon lays a fainter scent (SYS_Hunters §3.5: x0.4 when Wet > 0.5).
	const float Strength = Pawn->GetWet01() > 0.5f ? 0.4f : 1.f;
	const FVector Feet = Pawn->GetPosM();
	const FVector OnGround(Feet.X, Feet.Y, Terrain.HeightAt(Feet.X, Feet.Y));

	// The pad points: the moment he leaves or meets the ground. Whether he was on his feet last frame
	// is kept in LastSpoorM itself (Z = -1e9 while he is off the ground; Initialize starts it there).
	const bool bWasOnFeet = LastSpoorM.Z > -1e8;
	if (bOnFeet != bWasOnFeet)
	{
		Lay(OnGround, HuntSpoor_Pad, Strength);
		if (!bOnFeet) LastSpoorM.Z = -1e9;
		return;
	}
	if (!bOnFeet) return;
	if (FVector::Dist2D(OnGround, LastSpoorM) >= HuntSpoor_StepM) Lay(OnGround, HuntSpoor_Track, Strength);
	(void)Dt;
}
