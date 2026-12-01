// Nets in flight and on him (ROADMAP C4, C25, C26; SYS_Hunters §9.2; IMPL_M2 §4.3, §5.4). A fixed pool of
// 16 plain structs simulated here and drawn by one actor of 16 procedural meshes: no actor per net, no
// physics, no collision channel. Hits are geometric against the dragon's body sphere and wing capsules.
//
// States (DragonHuntProjectiles.h): Flight (a folded bundle, ballistic) -> Bloom (opening over 0.35 s
// with a snap; the only state that catches) -> Drape (pinned to a wing or over his back, with slack) or
// Falling (missed, bounced, shed) -> Ground (a heap for 20 s) ; Burning (split by the spark, or burnt off
// on the ground) falls in two halves for 1.5 s of flame and is gone.

#include "DragonHuntProjectiles.h"
#include "DragonFlight.h"
#include "DragonHuntSubsystem.h"
#include "DragonHuntSfx.h"
#include "DragonPawn.h"
#include "DragonFX.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonPerception.h"
#include "ProceduralMeshComponent.h"
#include "Components/SceneComponent.h"
#include "Materials/MaterialInterface.h"
#include "Materials/MaterialInstanceDynamic.h"
#include "UObject/ConstructorHelpers.h"
#include "Engine/World.h"

namespace
{
	constexpr double M = DragonUnits::M;
	constexpr int32 N = FHuntNet::N;
	constexpr int32 NN = N * N;

	constexpr float DragPerS = 0.15f;
	constexpr float BloomS = 0.25f;            // the snap open
	constexpr float OpenTtiS = 0.45f;          // a net thrown at him opens this long before it reaches him
	constexpr float HandBloomDelayS = 0.3f;
	constexpr float ThrowBloomDelayS = 0.15f;
	constexpr float HandSpreadM = 6.f;
	constexpr float ThrowSpreadM = 9.f;
	constexpr float BundleFrac = 0.07f;        // a folded net is this share of its spread across
	constexpr float SweepStepM = 7.f;          // SYS_Hunters §9.2: hits swept in <= 7 m steps
	constexpr float CatchFrac = 0.4f;          // a blooming net catches within its radius x this of a volume
	                                           // (0.6 with a 3.6 m body sphere: 68 throws of 73 hit, playtest round 2)
	constexpr float CatchMinBloom = 0.15f;     // below this the net is still a bundle: it bounces
	constexpr float PinSlackM = 0.15f;
	constexpr float DrapeSettleS = 0.2f;       // the net wraps onto the wing over this long
	constexpr float GroundOffM = 0.05f;
	constexpr float GroundLifeS = 20.f;
	constexpr float GroundSettleS = 1.f;       // verlet stops this long after it lands (a still heap costs nothing)
	constexpr float FallMaxS = 6.f;
	constexpr float BurnS = 1.5f;
	constexpr float MaxFlightS = 8.f;
	constexpr float SplitM = 2.f;              // a spark sub-step this close to a flying net splits it
	constexpr float DrawRangeM = 400.f;
	constexpr float VerletDamp = 0.985f;
	constexpr double RimInvMass = 1.0 / 3.0;   // the sinker rim weighs 3x a mesh node
	constexpr float MeshDragPerS = 2.2f;       // air drag on the light mesh (per s, on its velocity)
	constexpr float RimDragPerS = 0.35f;       // ... and on the sinkers
	// The dragon's visual body for a throw-net draped over him (the hit sphere, BodyR 3.6 m, is a catch
	// volume, far bigger than his back): an ellipsoid round the chest, half-axes along / across / up.
	constexpr double BackAlongM = 1.9, BackAcrossM = 0.95, BackUpM = 0.85;
	constexpr double FoldedWingR = 0.35;       // a folded wing as a capsule
	constexpr double DrapeLiftM = 0.06;        // the cords sit on him, not in him

	inline bool IsRim(int32 I, int32 J) { return I == 0 || J == 0 || I == FHuntNet::N - 1 || J == FHuntNet::N - 1; }

	/** Where the camera was at the last UpdateVisuals (cords widen with distance so a net reads at 100 m). */
	FVector GNetCamM = FVector::ZeroVector;

	inline int32 Idx(int32 I, int32 J) { return J * N + I; }

	const TCHAR* AttachName(ERestraintAttach A)
	{
		switch (A)
		{
		case ERestraintAttach::WingL: return TEXT("wingL");
		case ERestraintAttach::WingR: return TEXT("wingR");
		case ERestraintAttach::Body: return TEXT("body");
		case ERestraintAttach::Legs: return TEXT("legs");
		case ERestraintAttach::Head: return TEXT("head");
		default: return TEXT("?");
		}
	}

	/** Two unit vectors spanning the plane normal to Nrm. */
	void Basis(const FVector& Nrm, FVector& T1, FVector& T2)
	{
		const FVector Ref = FMath::Abs(Nrm.Z) < 0.9 ? FVector::UpVector : FVector::ForwardVector;
		T1 = FVector::CrossProduct(Nrm, Ref).GetSafeNormal();
		T2 = FVector::CrossProduct(Nrm, T1).GetSafeNormal();
	}

	float SegmentDist(const FVector& P, const FVector& A, const FVector& B, FVector& OutClosest)
	{
		OutClosest = FMath::ClosestPointOnSegment(P, A, B);
		return (float)FVector::Dist(P, OutClosest);
	}

	float BloomDelay(EHuntGear G) { return G == EHuntGear::HandNet ? HandBloomDelayS : ThrowBloomDelayS; }

	/**
	 * The dragon's frame for a draped net: the wing's root, tip and up from ADragonPawn::GetWingFrameM (it
	 * follows the fold and the roll), or the hit geometry when there is no pawn.
	 */
	bool WingFrame(UWorld* World, const FHuntDragonGeometry& G, int32 Side, FVector& Root, FVector& Tip, FVector& Up)
	{
		if (UDragonHuntSubsystem* H = World ? UDragonHuntSubsystem::Get(World) : nullptr)
			if (const ADragonPawn* Pawn = H->GetPawn())
				return Pawn->GetWingFrameM(Side, Root, Tip, Up);
		if (!G.bValid) return false;
		Root = G.WingRootM[Side];
		Tip = G.WingTipM[Side];
		Up = FVector::UpVector;
		return true;
	}

	/** Body frame for a throw-net over his back: chest, forward (his heading), up. */
	bool BodyFrame(UWorld* World, const FHuntDragonGeometry& G, FVector& Chest, FVector& Fw)
	{
		if (UDragonHuntSubsystem* H = World ? UDragonHuntSubsystem::Get(World) : nullptr)
			if (const ADragonPawn* Pawn = H->GetPawn())
			{
				Chest = G.bValid ? G.BodyM : Pawn->GetPosM() + FVector(0.0, 0.0, 1.45);
				Fw = Pawn->GetActorForwardVector().GetSafeNormal2D();
				return true;
			}
		if (!G.bValid) return false;
		Chest = G.BodyM;
		const FVector Mid = (G.WingRootM[0] + G.WingRootM[1]) * 0.5;
		Fw = (G.BodyM - Mid).GetSafeNormal2D();
		if (Fw.IsNearlyZero()) Fw = FVector::ForwardVector;
		return true;
	}

	/** The pin target of node (i, j) of a draped net. */
	FVector PinTarget(const FHuntNet& Net, int32 I, int32 J, const FVector& Root, const FVector& Tip, const FVector& Up, const FVector& Chest, const FVector& Fw)
	{
		const FVector2D& UV = Net.Nodes[Idx(I, J)].PinUV;
		if (Net.Attach == ERestraintAttach::Body)
		{
			// Over his back and both folded wings (UV in metres from the chest: x along him, y across), the
			// rim falling to the turf round him.
			const FVector Ri = FVector::CrossProduct(FVector::UpVector, Fw).GetSafeNormal();
			return Chest + FVector(0.0, 0.0, 1.3) + Fw * UV.X + Ri * UV.Y;
		}
		// On the wing (playtest round 2: a stiff ladder past the tip). u along the span (0.15..0.85); v from
		// the leading edge (0) over the top to the trailing edge (0.6) and on, hanging off it. The chord axis
		// is his heading laid into the wing's plane, so the leading row sits on the leading edge whatever the
		// fold, the roll or the side.
		const FVector Span = Tip - Root;
		const FVector S = Span.GetSafeNormal();
		FVector Chord = (Fw - S * FVector::DotProduct(Fw, S)).GetSafeNormal();
		if (Chord.IsNearlyZero()) Chord = FVector::CrossProduct(Up, S).GetSafeNormal();
		const double U = UV.X, V = UV.Y;
		const double ChordM = FMath::Lerp(2.4, 1.0, U);                 // broad at the root, narrow at the tip
		const double Lead = 0.12 * ChordM;                               // the frame line runs along the arm: the edge is just ahead
		const FVector Base = Root + Span * U;
		if (V < 0.08)
		{
			// The leading row: wrapped round under the leading edge.
			const double W = V / 0.08;
			return Base + Chord * (Lead + 0.06 * (1.0 - W)) + Up * FMath::Lerp(-0.22, 0.08, W);
		}
		if (V <= 0.6)
		{
			// Over the top of the membrane, lying on it.
			const double W = (V - 0.08) / 0.52;
			return Base + Chord * FMath::Lerp(Lead, Lead - ChordM, W) + Up * (0.08 + 0.05 * FMath::Sin(W * PI));
		}
		// Off the trailing edge: hanging, at most 0.8 m below the wing's surface (the stream is added after).
		const double W = (V - 0.6) / 0.4;
		return Base + Chord * (Lead - ChordM - 0.25 * W) - Up * FMath::Min(0.8, 0.75 * W);
	}

	/** The 8 pegs of a throw-net over him: where its rim meets the turf round his body (ellipse 3.3 x 2.5 m). */
	constexpr int32 NumPegs = 8;
	constexpr double PegAlongM = 3.3, PegAcrossM = 2.5;

	/**
	 * Where a throw-net's cord rests at horizontal point P: on the highest of his back (the ellipsoid
	 * round the chest), his folded wings (capsules root -> tip) and the ground. -1e9 when nothing is under.
	 */
	double RestHeight(const FVector& P, const FVector& Chest, const FVector& Fw, const FHuntDragonGeometry& G)
	{
		double Z = -1e9;
		const FVector Ri = FVector::CrossProduct(FVector::UpVector, Fw).GetSafeNormal();
		const FVector D = P - Chest;
		const double U = FVector::DotProduct(D, Fw) / BackAlongM, V = FVector::DotProduct(D, Ri) / BackAcrossM;
		const double Q = 1.0 - U * U - V * V;
		if (Q > 0.0) Z = Chest.Z + BackUpM * FMath::Sqrt(Q);
		if (G.bValid)
			for (int32 s = 0; s < 2; ++s)
			{
				// Closest point of the wing's line in the plane, then the capsule's top there.
				const FVector A = G.WingRootM[s], B = G.WingTipM[s];
				const FVector2D A2(A.X, A.Y), B2(B.X, B.Y), P2(P.X, P.Y);
				const FVector2D AB = B2 - A2;
				const double L2 = AB.SizeSquared();
				const double T = L2 > 1e-6 ? FMath::Clamp(FVector2D::DotProduct(P2 - A2, AB) / L2, 0.0, 1.0) : 0.0;
				const FVector C = FMath::Lerp(A, B, T);
				const double Dxy2 = FVector2D::DistSquared(P2, FVector2D(C.X, C.Y));
				if (Dxy2 < FoldedWingR * FoldedWingR) Z = FMath::Max(Z, C.Z + FMath::Sqrt(FoldedWingR * FoldedWingR - Dxy2));
			}
		return Z;
	}
}

// =============================================================================================
// FDragonHuntProjectiles
// =============================================================================================

void FDragonHuntProjectiles::Init(UWorld* World)
{
	WorldRef = World;
	Reset();
	if (!World || PoolActor.IsValid()) return;
	FActorSpawnParameters Sp;
	Sp.ObjectFlags |= RF_Transient;
	Sp.SpawnCollisionHandlingOverride = ESpawnActorCollisionHandlingMethod::AlwaysSpawn;
	PoolActor = World->SpawnActor<ADragonHuntNetPool>(ADragonHuntNetPool::StaticClass(), FTransform::Identity, Sp);
}

void FDragonHuntProjectiles::Shutdown()
{
	Reset();
	if (ADragonHuntNetPool* A = PoolActor.Get()) A->Destroy();
	PoolActor.Reset();
	WorldRef.Reset();
}

void FDragonHuntProjectiles::Reset()
{
	HitCount = 0;
	MissCount = 0;
	for (int32 k = 0; k < PoolSize; ++k)
	{
		Nets[k] = FHuntNet();
		Nets[k].MeshSlot = k;
	}
	if (ADragonHuntNetPool* A = PoolActor.Get())
		for (int32 k = 0; k < PoolSize; ++k) A->Draw(k, nullptr);
}

int32 FDragonHuntProjectiles::Launch(EHuntGear Gear, const FVector& FromM, const FVector& VelM, float Tti, int32 Thrower, bool bAtDragon)
{
	// A free slot; else the oldest heap on the ground, else the oldest net already falling away from him.
	int32 Slot = INDEX_NONE;
	for (int32 k = 0; k < PoolSize && Slot == INDEX_NONE; ++k)
		if (Nets[k].State == EHuntNetState::Free) Slot = k;
	for (EHuntNetState Evict : { EHuntNetState::Ground, EHuntNetState::Falling })
	{
		if (Slot != INDEX_NONE) break;
		float Oldest = -1.f;
		for (int32 k = 0; k < PoolSize; ++k)
			if (Nets[k].State == Evict && Nets[k].StateT > Oldest) { Oldest = Nets[k].StateT; Slot = k; }
	}
	if (Slot == INDEX_NONE) return INDEX_NONE;

	FHuntNet& Net = Nets[Slot];
	Net = FHuntNet();
	Net.Id = NextId++;
	Net.MeshSlot = Slot;
	Net.Gear = Gear;
	Net.State = EHuntNetState::Flight;
	Net.CentreM = FromM;
	Net.VelM = VelM;
	Net.UpM = VelM.GetSafeNormal();
	if (Net.UpM.IsNearlyZero()) Net.UpM = FVector::UpVector;
	Net.SpreadM = Gear == EHuntGear::HandNet ? HandSpreadM : ThrowSpreadM;
	Net.bAtDragon = bAtDragon;
	Net.Tti = Tti;
	Net.Thrower = Thrower;
	Net.Attach = Gear == EHuntGear::HandNet ? ERestraintAttach::WingL : ERestraintAttach::Body;
	// A throw-net cast from close by leaves the hands already spreading (the cast IS the opening): it must
	// not arrive as a bundle and bounce off him (round 1: casts from 4 m all missed).
	if (Gear == EHuntGear::ThrowNet && bAtDragon && Tti <= OpenTtiS + BloomS)
	{
		Net.State = EHuntNetState::Bloom;
		Net.Bloom01 = 0.4f;
		Net.StateT = 0.4f * BloomS;
	}
	OpenGrid(Net);
	for (FHuntNetNode& Nd : Net.Nodes) Nd.Prev = Nd.P - VelM * (1.0 / 60.0);
	return Net.Id;
}

void FDragonHuntProjectiles::OpenGrid(FHuntNet& Net)
{
	// The flying net, laid out round its centre in the plane facing along the throw: a folded bundle that
	// opens to its full spread as Bloom01 goes 0 -> 1. The rim trails (the weighted edge lags the cup) and
	// the mesh flutters: that cupped, rippling disc is what reads as "net" at 50 m.
	// Round, not square (playtest round 1: "a trellis"): the grid is mapped onto a disc, so its cords run
	// as curved lines and its rim is a circle; the heavy sinker rim LEADS (it was thrown sinkers first) and
	// the light centre trails: a bell opening toward him (round 2: the trailing rim read as a dish).
	FVector T1, T2;
	Basis(Net.UpM, T1, T2);
	const float B01 = FMath::Clamp(Net.Bloom01, 0.f, 1.f);
	const double Half = 0.5 * Net.SpreadM * FMath::Lerp(BundleFrac, 1.f, B01);
	for (int32 J = 0; J < N; ++J)
		for (int32 I = 0; I < N; ++I)
		{
			const double A = 2.0 * I / (N - 1) - 1.0, B = 2.0 * J / (N - 1) - 1.0;
			const double X = A * FMath::Sqrt(1.0 - 0.5 * B * B), Y = B * FMath::Sqrt(1.0 - 0.5 * A * A);   // square -> disc
			const double R2 = X * X + Y * Y;           // 0 at the centre, 1 at the rim
			const double Flutter = 0.06 * Half * FMath::Sin(Net.Age * 17.0 + I * 1.3 + J * 0.7) * (1.0 - 0.6 * R2);
			const double Bell = (0.38 + 0.2 * (1.0 - B01)) * Half * R2;
			FHuntNetNode& Nd = Net.Nodes[Idx(I, J)];
			// An uneven knot here and there (hand-made, wet): a net, not a machined dish.
			const double Lump = 0.035 * Half * FMath::Sin(I * 2.3 + J * 1.7 + Net.Id * 0.9);
			Nd.P = Net.CentreM + (T1 * X + T2 * Y) * (Half * (1.0 - 0.1 * R2) + Lump) + Net.UpM * Bell + Net.UpM * Flutter;
			Nd.bPinned = false;
		}
}

void FDragonHuntProjectiles::Tick(float Dt, const FHuntDragonGeometry& Dragon, const DragonCore::Hunt::Perception::TerrainQuery& Terrain, TArray<FHuntHit>& OutHits)
{
	if (bFrozen || Dt <= 0.f) return;
	UWorld* World = WorldRef.Get();
	UDragonHuntSubsystem* Hunt = World ? UDragonHuntSubsystem::Get(World) : nullptr;

	for (FHuntNet& Net : Nets)
	{
		if (Net.State == EHuntNetState::Free) continue;
		Net.Age += Dt;
		Net.StateT += Dt;

		switch (Net.State)
		{
		case EHuntNetState::Flight:
		case EHuntNetState::Bloom:
		{
			// Ballistic with a little drag (SYS_Hunters §9.2): the centre carries the net.
			const FVector From = Net.CentreM;
			Net.VelM.Z -= Gravity * Dt;
			Net.VelM *= FMath::Exp(-DragPerS * Dt);
			Net.CentreM += Net.VelM * Dt;
			Net.Tti -= Dt;
			const FVector Dir = Net.VelM.GetSafeNormal();
			if (!Dir.IsNearlyZero()) Net.UpM = Dir;

			// A net thrown at him stays a tight bundle until it is about to reach him (Tti, or the distance
			// to his body over the closing speed when he has changed his line), then snaps open.
			bool bOpen = Net.Age >= BloomDelay(Net.Gear);
			if (Net.bAtDragon)
			{
				bOpen = Net.Tti <= OpenTtiS || Net.Age > MaxFlightS * 0.5f;
				if (!bOpen && Dragon.bValid)
				{
					// To the NEAREST catch volume (a wing is far bigger than his trunk: measured to the chest
					// alone, a net from the side met the wing still folded and bounced, round 2).
					FVector Near;
					const FVector Hip = Dragon.HipM.IsZero() ? Dragon.BodyM : Dragon.HipM;
					double Reach = SegmentDist(Net.CentreM, Dragon.BodyM, Hip, Near) - Dragon.BodyR;
					FVector NearAt = Near;
					for (int32 W = 0; W < 2; ++W)
					{
						FVector Cw;
						const double Dw = SegmentDist(Net.CentreM, Dragon.WingRootM[W], Dragon.WingTipM[W], Cw) - Dragon.WingR;
						if (Dw < Reach) { Reach = Dw; NearAt = Cw; }
					}
					const FVector Rel = NearAt - Net.CentreM;
					const double Closing = FVector::DotProduct(Net.VelM - Dragon.VelM, Rel.GetSafeNormal());
					bOpen = Closing > 1.0 && FMath::Max(0.0, Reach) / Closing <= OpenTtiS;
				}
			}
			if (Net.State == EHuntNetState::Flight && bOpen)
			{
				// The bloom: the readable snap of the net opening (STORY_BIBLE §6.4).
				Net.State = EHuntNetState::Bloom;
				Net.StateT = 0.f;
				if (World) DragonHuntSfx::NetSnap(World, Net.CentreM * M);
			}
			if (Net.State == EHuntNetState::Bloom) Net.Bloom01 = FMath::Min(1.f, Net.StateT / BloomS);
			OpenGrid(Net);
			for (FHuntNetNode& Nd : Net.Nodes) Nd.Prev = Nd.P - Net.VelM * Dt;

			ERestraintAttach Attach = ERestraintAttach::WingL;
			FVector At = FVector::ZeroVector;
			if (Net.bAtDragon && Dragon.bValid) Net.ClosestM = FMath::Min(Net.ClosestM, Clearance(Net, Net.CentreM, Dragon));
			if (Net.bAtDragon && Dragon.bValid && TestHit(Net, From, Net.CentreM, Dragon, Attach, At))
			{
				Net.bAtDragon = false;
				if (Net.State == EHuntNetState::Bloom && Net.Bloom01 >= CatchMinBloom)
				{
					++HitCount;
					// It caught. The subsystem hands this to the restraint component and, if it takes it,
					// calls Drape; if not (captive, struggling), the net simply falls from here.
					FHuntHit& Hit = OutHits.AddDefaulted_GetRef();
					Hit.Kind = Net.Gear == EHuntGear::HandNet ? ERestraintKind::HandNet : ERestraintKind::ThrowNet;
					Hit.Attach = Attach;
					Hit.AtM = At;
					Hit.FromDirM = Dir;
					Hit.NetId = Net.Id;
					Hit.Thrower = Net.Thrower;
					// Difficulty grip (Tuning::BindMul) and the playtest dial scale the hit's Bind.
					float Mul = 1.f;
					if (Hunt)
					{
						const bool bHand = Net.Gear == EHuntGear::HandNet;
						const float Base = bHand ? 24.f : 30.f;
						Mul = (float)Hunt->GetTuning().BindMul * Hunt->GetWorldDef().Tune(FName(bHand ? TEXT("HandNetBind") : TEXT("ThrowNetBind")), Base) / Base;
					}
					Hit.BindMul = Mul;
					Net.VelM = Dragon.VelM + (Net.VelM - Dragon.VelM) * 0.2;
				}
				else
				{
					// A folded bundle bounces off his hide.
					Net.VelM = Dragon.VelM - Net.VelM * 0.25;
					Net.ClosestM = 0.f;
					NoteMiss(Net, TEXT("bundle"));
				}
				Net.State = EHuntNetState::Falling;
				Net.StateT = 0.f;
				break;
			}
			// Past him, short, or into the ground: it comes down.
			if (Net.bAtDragon && Net.Tti < -0.6f) NoteMiss(Net, TEXT("past"));
			const double G = Terrain.HeightAt(Net.CentreM.X, Net.CentreM.Y);
			if (Net.CentreM.Z <= G + 0.3 || Net.Age > MaxFlightS)
			{
				if (Net.bAtDragon) NoteMiss(Net, TEXT("short"));
				Net.bAtDragon = false;
				Net.State = EHuntNetState::Falling;
				Net.StateT = 0.f;
			}
			break;
		}
		case EHuntNetState::Drape:
			Net.VelM = Dragon.VelM;
			StepVerlet(Net, Dt, Dragon, Terrain);
			break;
		case EHuntNetState::Falling:
		{
			StepVerlet(Net, Dt, Dragon, Terrain);
			// Settled when its centre has almost stopped near the ground.
			const double G = Terrain.HeightAt(Net.CentreM.X, Net.CentreM.Y);
			const bool bLow = Net.CentreM.Z < G + 0.8;
			if ((bLow && Net.StateT > 0.5f && Net.VelM.SizeSquared() < 0.25) || Net.StateT > FallMaxS)
			{
				Net.State = EHuntNetState::Ground;
				Net.StateT = 0.f;
			}
			break;
		}
		case EHuntNetState::Ground:
			if (Net.StateT < GroundSettleS) StepVerlet(Net, Dt, Dragon, Terrain);
			if (Net.StateT > GroundLifeS) Net.State = EHuntNetState::Free;
			break;
		case EHuntNetState::Burning:
		{
			StepVerlet(Net, Dt, Dragon, Terrain);
			// Flame along the cords on the hunt FX channel (its own budget: plasma and spray stay crisp).
			if (World)
				if (ADragonFX* FX = ADragonFX::Get(World))
				{
					const int32 Puffs = FMath::Clamp(FMath::RoundToInt(Dt * 40.f), 1, 3);
					for (int32 p = 0; p < Puffs; ++p)
					{
						const FHuntNetNode& Nd = Net.Nodes[FMath::RandRange(0, NN - 1)];
						FDragonPuff F;
						F.Channel = 1;
						F.Kind = EDragonPuff::Glow;
						F.Pos = Nd.P * M;
						F.Vel = FVector(FMath::FRandRange(-40.f, 40.f), FMath::FRandRange(-40.f, 40.f), FMath::FRandRange(80.f, 180.f));
						F.Drag = 1.5f;
						F.Buoyancy = 150.f;
						F.Life = FMath::FRandRange(0.35f, 0.7f);
						F.Size0 = 35.f;
						F.Size1 = 110.f;
						F.Colour0 = FLinearColor(1.f, 0.55f, 0.18f) * 3.f;
						F.Colour1 = FLinearColor(0.6f, 0.12f, 0.03f) * 0.6f;
						F.FadeIn = 0.1f;
						FX->Spawn(F);
					}
					if (FMath::FRand() < Dt * 6.f)
					{
						FDragonPuff S;
						S.Channel = 1;
						S.Kind = EDragonPuff::Smoke;
						S.Pos = Net.CentreM * M;
						S.Vel = FVector(0.f, 0.f, 120.f);
						S.Drag = 1.2f;
						S.Buoyancy = 90.f;
						S.Life = 1.6f + FMath::FRand();
						S.Size0 = 80.f;
						S.Size1 = 380.f;
						S.Colour0 = FLinearColor(0.32f, 0.29f, 0.26f);
						S.Colour1 = FLinearColor(0.5f, 0.48f, 0.46f);
						S.Intensity = 0.35f;
						FX->Spawn(S);
					}
				}
			if (Net.StateT > BurnS) Net.State = EHuntNetState::Free;
			break;
		}
		default:
			break;
		}
	}
}

void FDragonHuntProjectiles::StepVerlet(FHuntNet& Net, float Dt, const FHuntDragonGeometry& Dragon, const DragonCore::Hunt::Perception::TerrainQuery& Terrain)
{
	if (Net.State == EHuntNetState::Drape)
	{
		// Held to the wing frame (C26): every node rides its pin point, hanging a slack 0.15 m below it and
		// fluttering with the beat; for the first 0.2 s it wraps on from where it struck.
		FVector Root[2] = { FVector::ZeroVector, FVector::ZeroVector };
		FVector Tip[2] = { FVector::ZeroVector, FVector::ZeroVector };
		FVector Up[2] = { FVector::UpVector, FVector::UpVector };
		FVector Chest = Dragon.BodyM, Fw = FVector::ForwardVector;
		UWorld* World = WorldRef.Get();
		const int32 Side = Net.Attach == ERestraintAttach::WingR ? 1 : 0;
		bool bFrame;
		if (Net.Attach == ERestraintAttach::Body) bFrame = BodyFrame(World, Dragon, Chest, Fw);
		else bFrame = WingFrame(World, Dragon, Side, Root[Side], Tip[Side], Up[Side]);
		if (!bFrame) return;
		const float Settle = FMath::SmoothStep(0.f, DrapeSettleS, Net.StateT);
		// The air he flies through: the loose edges stream aft, the sinker rim hangs and swings under the wing.
		const double Speed = Dragon.VelM.Size();
		const FVector Aft = Speed > 1.0 ? -Dragon.VelM / Speed : FVector::ZeroVector;
		const double Stream = FMath::Clamp(Speed / 35.0, 0.0, 1.0);
		const bool bBody = Net.Attach == ERestraintAttach::Body;
		// The wing's drape lies on the chord: his heading too (BodyFrame), so the leading row finds the edge.
		if (!bBody)
		{
			FVector C2;
			BodyFrame(World, Dragon, C2, Fw);
		}
		FVector Sum = FVector::ZeroVector;
		for (int32 J = 0; J < N; ++J)
			for (int32 I = 0; I < N; ++I)
			{
				FHuntNetNode& Nd = Net.Nodes[Idx(I, J)];
				FVector T = PinTarget(Net, I, J, Root[Side], Tip[Side], Up[Side], Chest, Fw);
				FVector Hang = FVector::ZeroVector;
				if (bBody)
				{
					// Over the hump: the planar point dropped onto his back, wings or the ground; the rim pegged.
					T.Z = FMath::Max(RestHeight(T, Chest, Fw, Dragon), Terrain.HeightAt(T.X, T.Y)) + DrapeLiftM;
					if (IsRim(I, J)) T.Z = Terrain.HeightAt(T.X, T.Y) + GroundOffM;
				}
				else
				{
					// On the membrane it barely stirs; off the trailing edge it streams aft with his airspeed and
					// flutters with the beat, the sinker row swinging lowest (all within 0.8 m of the wing).
					const double Off = FMath::Clamp((Nd.PinUV.Y - 0.6) / 0.4, 0.0, 1.0);
					Hang = Up[Side] * (0.03 * FMath::Sin(Net.Age * 9.0 + I * 0.9 + J * 1.7));
					Hang += Aft * ((0.15 + 0.85 * Off * Off) * Stream * 0.8);
					Hang += Up[Side] * (-0.12 * Off * FMath::Sin(Net.Age * 6.0 + I * 0.7));
					if (J == N - 1) Hang += Aft * (0.18 * FMath::Sin(Net.Age * 2.6 + I * 0.8)) * (0.4 + 0.6 * Stream) - Up[Side] * 0.1;
					if (Hang.Size() > 0.8) Hang = Hang.GetSafeNormal() * 0.8;
				}
				const FVector Want = T + Hang;
				// Prev holds where the node was when it struck (Drape), carried along with him while it wraps.
				Nd.P = Settle >= 1.f ? Want : FMath::Lerp(Nd.Prev + Dragon.VelM * Net.StateT, Want, (double)Settle);
				// A throw-net's rim (or a wing folded on the ground) lies on the turf, never in it.
				Nd.P.Z = FMath::Max(Nd.P.Z, Terrain.HeightAt(Nd.P.X, Nd.P.Y) + GroundOffM);
				Sum += Nd.P;
			}
		Net.CentreM = Sum / NN;
		return;
	}

	// Free cloth: verlet with gravity and per-node air drag (the light mesh drags, the sinkers fall: a
	// falling net bells and streams), 3 constraint passes with the rim 3x the mass, the ground under every node.
	const FVector G = FVector(0.0, 0.0, -Gravity * Dt * Dt);
	const double MeshKeep = FMath::Exp(-MeshDragPerS * Dt), RimKeep = FMath::Exp(-RimDragPerS * Dt);
	for (int32 J = 0; J < N; ++J)
		for (int32 I = 0; I < N; ++I)
		{
			FHuntNetNode& Nd = Net.Nodes[Idx(I, J)];
			const FVector V = (Nd.P - Nd.Prev) * (VerletDamp * (IsRim(I, J) ? RimKeep : MeshKeep));
			Nd.Prev = Nd.P;
			Nd.P += V + G;
		}
	// A burning net has split down the middle (STORY_BIBLE: the spark "splits" it): its halves part.
	const bool bSplit = Net.State == EHuntNetState::Burning;
	const double Rest = Net.SpreadM / (N - 1) * (bSplit ? 0.85 : 1.0);   // burning cords shrink
	for (int32 Pass = 0; Pass < 3; ++Pass)
		for (int32 J = 0; J < N; ++J)
			for (int32 I = 0; I < N; ++I)
			{
				FHuntNetNode& A = Net.Nodes[Idx(I, J)];
				for (int32 Dir = 0; Dir < 2; ++Dir)
				{
					const int32 I2 = I + (Dir == 0 ? 1 : 0), J2 = J + (Dir == 1 ? 1 : 0);
					if (I2 >= N || J2 >= N) continue;
					if (bSplit && Dir == 0 && I == N / 2 - 1) continue;
					FHuntNetNode& B = Net.Nodes[Idx(I2, J2)];
					const FVector D = B.P - A.P;
					const double L = D.Size();
					if (L < 1e-6 || L <= Rest) continue;   // cords pull, never push: a heap crumples
					const double Wa = IsRim(I, J) ? RimInvMass : 1.0, Wb = IsRim(I2, J2) ? RimInvMass : 1.0;
					const FVector C = D * ((L - Rest) / L / (Wa + Wb));
					A.P += C * Wa;
					B.P -= C * Wb;
				}
			}
	FVector Sum = FVector::ZeroVector;
	for (FHuntNetNode& Nd : Net.Nodes)
	{
		const double H = Terrain.HeightAt(Nd.P.X, Nd.P.Y) + GroundOffM;
		if (Nd.P.Z < H)
		{
			Nd.P.Z = H;
			// Friction on the turf: most of the slide goes.
			Nd.Prev.X = FMath::Lerp(Nd.Prev.X, Nd.P.X, 0.6);
			Nd.Prev.Y = FMath::Lerp(Nd.Prev.Y, Nd.P.Y, 0.6);
			Nd.Prev.Z = FMath::Max(Nd.Prev.Z, Nd.P.Z);
		}
		Sum += Nd.P;
	}
	const FVector NewCentre = Sum / NN;
	Net.VelM = Dt > 0.f ? (NewCentre - Net.CentreM) / Dt : FVector::ZeroVector;
	Net.CentreM = NewCentre;
}

float FDragonHuntProjectiles::Clearance(const FHuntNet& Net, const FVector& P, const FHuntDragonGeometry& Dragon)
{
	// As TestHit, at the net's full spread (a near miss is measured against the net it would have been).
	const float Grow = CatchFrac * Net.SpreadM * 0.5f;
	const FVector Hip = Dragon.HipM.IsZero() ? Dragon.BodyM : Dragon.HipM;
	FVector C;
	float Best = SegmentDist(P, Dragon.BodyM, Hip, C) - (Dragon.BodyR + Grow);
	for (int32 s = 0; s < 2; ++s) Best = FMath::Min(Best, SegmentDist(P, Dragon.WingRootM[s], Dragon.WingTipM[s], C) - (Dragon.WingR + Grow));
	return Best;
}

void FDragonHuntProjectiles::NoteMiss(FHuntNet& Net, const TCHAR* Why)
{
	if (!Net.bAtDragon && FCString::Strcmp(Why, TEXT("bundle")) != 0) return;
	Net.bAtDragon = false;
	++MissCount;
	FString Who = TEXT("-");
	if (UWorld* World = WorldRef.Get())
		if (const UDragonHuntSubsystem* Hunt = UDragonHuntSubsystem::Get(World))
			if (Hunt->GetPeople().IsValidIndex(Net.Thrower)) Who = Hunt->GetPeople()[Net.Thrower].Id.ToString();
	UE_LOG(LogDragon, Log, TEXT("[Hunt] miss %d %s by=%.1fm (%s) %s"), Net.Id, Net.Gear == EHuntGear::HandNet ? TEXT("handnet") : TEXT("thrownet"),
		FMath::Max(0.f, Net.ClosestM), Why, *Who);
}

bool FDragonHuntProjectiles::TestHit(const FHuntNet& Net, const FVector& From, const FVector& To, const FHuntDragonGeometry& Dragon, ERestraintAttach& OutAttach, FVector& OutAt) const
{
	// The net's centre swept From -> To in <= 7 m steps against the trunk capsule (chest -> hip) and both
	// wing capsules, each grown by CatchFrac of the open net's radius (C25: geometric, no collision channel).
	const float R = Net.SpreadM * 0.5f * Net.Bloom01;
	const float Grow = CatchFrac * R;
	const FVector Hip = Dragon.HipM.IsZero() ? Dragon.BodyM : Dragon.HipM;
	const double Len = FVector::Dist(From, To);
	const int32 Steps = FMath::Max(1, FMath::CeilToInt((float)(Len / SweepStepM)));
	for (int32 k = 1; k <= Steps; ++k)
	{
		const FVector P = FMath::Lerp(From, To, (double)k / Steps);
		FVector CW[2];
		const float DW0 = SegmentDist(P, Dragon.WingRootM[0], Dragon.WingTipM[0], CW[0]);
		const float DW1 = SegmentDist(P, Dragon.WingRootM[1], Dragon.WingTipM[1], CW[1]);
		FVector CB;
		const float DB = SegmentDist(P, Dragon.BodyM, Hip, CB);
		const bool bBody = DB < Dragon.BodyR + Grow;
		const bool bWing0 = DW0 < Dragon.WingR + Grow;
		const bool bWing1 = DW1 < Dragon.WingR + Grow;
		if (!bBody && !bWing0 && !bWing1) continue;

		const int32 Near = DW0 <= DW1 ? 0 : 1;
		if (Net.Gear == EHuntGear::ThrowNet)
		{
			OutAttach = ERestraintAttach::Body;
			OutAt = CB + (P - CB).GetSafeNormal() * Dragon.BodyR;
		}
		else if (bWing0 || bWing1)
		{
			// The wing whose capsule is nearest the contact.
			const int32 W = (bWing0 && bWing1) ? Near : (bWing0 ? 0 : 1);
			OutAttach = W == 0 ? ERestraintAttach::WingL : ERestraintAttach::WingR;
			OutAt = CW[W];
		}
		else
		{
			// Body contact with a hand net: it wraps the nearer wing.
			OutAttach = Near == 0 ? ERestraintAttach::WingL : ERestraintAttach::WingR;
			OutAt = CW[Near];
		}
		return true;
	}
	return false;
}

void FDragonHuntProjectiles::Drape(int32 NetId, ERestraintAttach Attach, int32 RestraintId)
{
	FHuntNet* Net = nullptr;
	for (FHuntNet& Nt : Nets)
		if (Nt.Id == NetId && Nt.State != EHuntNetState::Free) { Net = &Nt; break; }
	if (!Net) return;
	Net->State = EHuntNetState::Drape;
	Net->StateT = 0.f;
	Net->Attach = Attach;
	Net->RestraintId = RestraintId;
	Net->bAtDragon = false;
	Net->Tti = 99.f;
	Net->Bloom01 = 1.f;
	for (int32 J = 0; J < N; ++J)
		for (int32 I = 0; I < N; ++I)
		{
			FHuntNetNode& Nd = Net->Nodes[Idx(I, J)];
			Nd.bPinned = true;
			Nd.Prev = Nd.P;   // where it struck: the wrap starts here
			const double A = (double)I / (N - 1), B = (double)J / (N - 1);
			if (Attach == ERestraintAttach::Body)
			{
				// The square grid mapped to a disc, the disc to the ellipse of pegs round him; the rim gathers
				// to the 8 pegs (the cords between them sag inward on the turf).
				const double X = 2.0 * A - 1.0, Y = 2.0 * B - 1.0;
				double DX = X * FMath::Sqrt(1.0 - 0.5 * Y * Y), DY = Y * FMath::Sqrt(1.0 - 0.5 * X * X);
				if (IsRim(I, J))
				{
					const double Ang = FMath::Atan2(DY, DX);
					const double Peg = FMath::RoundToDouble(Ang / (2.0 * PI / NumPegs)) * (2.0 * PI / NumPegs);
					const double Pull = 0.55 + 0.45 * FMath::Cos((Ang - Peg) * NumPegs * 0.5);   // 1 at a peg, less between
					DX = FMath::Cos(Ang) * Pull;
					DY = FMath::Sin(Ang) * Pull;
				}
				Nd.PinUV = FVector2D(DX * PegAlongM, DY * PegAcrossM);                       // metres over his back
			}
			else
				Nd.PinUV = FVector2D(FMath::Lerp(0.10, 0.72, A), B);                          // u along the span (inside the tip), v over the chord and off it
		}

	// The subsystem logs the "[Hunt] hit" telemetry line with the Bind it produced (IMPL_M2 §8.7).
	UE_LOG(LogDragon, Verbose, TEXT("[Hunt] drape net %d %s restraint=%d"), NetId, AttachName(Attach), RestraintId);
}

void FDragonHuntProjectiles::Release(int32 RestraintId, bool bBurn)
{
	if (RestraintId <= 0) return;
	for (FHuntNet& Net : Nets)
	{
		if (Net.State != EHuntNetState::Drape || Net.RestraintId != RestraintId) continue;
		// It comes away with his motion and drops (or burns off him, falling in two halves).
		for (FHuntNetNode& Nd : Net.Nodes)
		{
			Nd.bPinned = false;
			Nd.Prev = Nd.P - Net.VelM * (1.0 / 60.0);
		}
		Net.State = bBurn ? EHuntNetState::Burning : EHuntNetState::Falling;
		Net.StateT = 0.f;
		Net.RestraintId = 0;
	}
}

bool FDragonHuntProjectiles::SparkSegment(const FVector& AM, const FVector& BM)
{
	bool bAny = false;
	for (FHuntNet& Net : Nets)
	{
		if (Net.State != EHuntNetState::Flight && Net.State != EHuntNetState::Bloom) continue;
		FVector C;
		const float D = SegmentDist(Net.CentreM, AM, BM, C);
		if (D > SplitM + 0.5f * Net.SpreadM * 0.5f * Net.Bloom01) continue;
		// Split: it stops being a threat and comes down burning in two halves (verlet takes over).
		Net.State = EHuntNetState::Burning;
		Net.StateT = 0.f;
		Net.bAtDragon = false;
		for (FHuntNetNode& Nd : Net.Nodes) Nd.Prev = Nd.P - Net.VelM * 0.4 * (1.0 / 60.0);
		bAny = true;
		UE_LOG(LogDragon, Log, TEXT("[Hunt] spark split net %d"), Net.Id);
	}
	return bAny;
}

void FDragonHuntProjectiles::BurnNear(const FVector& AtM, float RadiusM)
{
	for (FHuntNet& Net : Nets)
	{
		if (Net.State != EHuntNetState::Ground && Net.State != EHuntNetState::Falling) continue;
		if (FVector::Dist(Net.CentreM, AtM) > RadiusM + Net.SpreadM * 0.3f) continue;
		Net.State = EHuntNetState::Burning;
		Net.StateT = 0.f;
	}
}

int32 FDragonHuntProjectiles::CountInFlightAtDragon() const
{
	int32 C = 0;
	for (const FHuntNet& Net : Nets)
		if (Net.bAtDragon && (Net.State == EHuntNetState::Flight || Net.State == EHuntNetState::Bloom)) ++C;
	return C;
}

int32 FDragonHuntProjectiles::CountLive() const
{
	int32 C = 0;
	for (const FHuntNet& Net : Nets)
		if (Net.State != EHuntNetState::Free) ++C;
	return C;
}

void FDragonHuntProjectiles::GetThreats(TArray<FHuntThreat>& Out) const
{
	// Appends (the subsystem adds the throwers' wind-ups to the same list).
	for (const FHuntNet& Net : Nets)
	{
		if (!Net.bAtDragon || (Net.State != EHuntNetState::Flight && Net.State != EHuntNetState::Bloom)) continue;
		FHuntThreat& T = Out.AddDefaulted_GetRef();
		T.Id = Net.Id;
		T.Gear = Net.Gear;
		T.PosM = Net.CentreM;
		T.VelM = Net.VelM;
		T.Tti = FMath::Max(0.f, Net.Tti);
		T.bWindingUp = false;
		// Roughly where it left the hand (the HUD's line back to the thrower).
		T.FromM = Net.CentreM - Net.VelM * Net.Age + FVector(0.0, 0.0, -0.5 * Gravity * Net.Age * Net.Age);
	}
}

const FHuntNet* FDragonHuntProjectiles::Find(int32 Id) const
{
	for (const FHuntNet& Net : Nets)
		if (Net.Id == Id && Net.State != EHuntNetState::Free) return &Net;
	return nullptr;
}

void FDragonHuntProjectiles::UpdateVisuals(const FVector& CamM, const FHuntDragonGeometry& Dragon)
{
	ADragonHuntNetPool* A = PoolActor.Get();
	if (!A) return;
	GNetCamM = CamM;
	for (int32 k = 0; k < PoolSize; ++k)
	{
		const FHuntNet& Net = Nets[k];
		const bool bShow = Net.State != EHuntNetState::Free && FVector::DistSquared(Net.CentreM, CamM) < (double)DrawRangeM * DrawRangeM;
		if (!bShow) { A->Draw(k, nullptr); continue; }
		// A still heap on the ground changes nothing: draw it once, then leave it.
		const bool bStill = Net.State == EHuntNetState::Ground && Net.StateT > GroundSettleS + 0.2f;
		if (bStill && A->Meshes.IsValidIndex(k) && A->Meshes[k] && A->Meshes[k]->IsVisible()) continue;
		A->Draw(k, &Net);
	}
}

int32 FDragonHuntProjectiles::StageNet(EHuntGear Gear, EHuntNetState State, const FVector& CentreM, const FVector& VelM, float Bloom01, ERestraintAttach Attach)
{
	// AutoShot staging (hunt_net_bloom, hunt_net_drape, hunt_hud_threats): the subsystem is frozen for the
	// shot, so the net is laid out and drawn here at once.
	UWorld* World = WorldRef.Get();
	UDragonHuntSubsystem* Hunt = World ? UDragonHuntSubsystem::Get(World) : nullptr;
	const FHuntDragonGeometry Geo = Hunt ? Hunt->GetGeometry() : FHuntDragonGeometry();
	double Tti = 99.0;
	if (Geo.bValid && VelM.SizeSquared() > 1.0) Tti = FVector::Dist(Geo.BodyM, CentreM) / VelM.Size();

	const bool bFlying = State == EHuntNetState::Flight || State == EHuntNetState::Bloom;
	const int32 Id = Launch(Gear, CentreM, VelM, (float)Tti, INDEX_NONE, bFlying);
	FHuntNet* Net = nullptr;
	for (FHuntNet& Nt : Nets)
		if (Nt.Id == Id) { Net = &Nt; break; }
	if (!Net) return INDEX_NONE;

	Net->Bloom01 = State == EHuntNetState::Flight ? 0.f : FMath::Clamp(Bloom01, 0.f, 1.f);
	Net->Age = State == EHuntNetState::Flight ? 0.f : BloomDelay(Gear) + Net->Bloom01 * BloomS;
	Net->State = State == EHuntNetState::Free ? EHuntNetState::Flight : State;
	Net->StateT = Net->State == EHuntNetState::Bloom ? Net->Bloom01 * BloomS : 0.f;
	OpenGrid(*Net);
	for (FHuntNetNode& Nd : Net->Nodes) Nd.Prev = Nd.P - VelM * (1.0 / 60.0);

	if (State == EHuntNetState::Drape)
	{
		// On the wing (or over his back) with no restraint behind it: nothing will release it but a Reset.
		Net->State = EHuntNetState::Bloom;
		Drape(Id, Gear == EHuntGear::ThrowNet ? ERestraintAttach::Body : Attach, -1);
		Net->StateT = DrapeSettleS;
		if (Hunt) StepVerlet(*Net, 1.f / 60.f, Geo, Hunt->GetTerrain());
	}
	else if ((State == EHuntNetState::Ground || State == EHuntNetState::Falling || State == EHuntNetState::Burning) && Hunt)
	{
		// Laid flat where it fell; a few settling steps so the heap hugs the ground.
		Net->UpM = FVector::UpVector;
		Net->Bloom01 = 0.7f;
		OpenGrid(*Net);
		for (FHuntNetNode& Nd : Net->Nodes) Nd.Prev = Nd.P;
		for (int32 s = 0; s < 30; ++s) StepVerlet(*Net, 1.f / 60.f, Geo, Hunt->GetTerrain());
	}
	if (ADragonHuntNetPool* A = PoolActor.Get()) A->Draw(Net->MeshSlot, Net);
	return Id;
}

// =============================================================================================
// ADragonHuntNetPool
// =============================================================================================

ADragonHuntNetPool::ADragonHuntNetPool()
{
	PrimaryActorTick.bCanEverTick = false;
	SetCanBeDamaged(false);
	USceneComponent* Root = CreateDefaultSubobject<USceneComponent>(TEXT("Root"));
	RootComponent = Root;

	static ConstructorHelpers::FObjectFinder<UMaterialInterface> Mat(TEXT("/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"));
	if (Mat.Succeeded()) NetMaterial = Mat.Object;

	Meshes.Reserve(FDragonHuntProjectiles::PoolSize);
	for (int32 k = 0; k < FDragonHuntProjectiles::PoolSize; ++k)
	{
		UProceduralMeshComponent* PM = CreateDefaultSubobject<UProceduralMeshComponent>(*FString::Printf(TEXT("Net%d"), k));
		PM->SetupAttachment(Root);
		PM->SetUsingAbsoluteLocation(true);
		PM->SetUsingAbsoluteRotation(true);
		PM->SetCollisionEnabled(ECollisionEnabled::NoCollision);
		PM->SetCanEverAffectNavigation(false);
		PM->bUseAsyncCooking = true;
		PM->SetCastShadow(true);   // a net's shadow on his wing and on the turf is half of reading it
		PM->SetVisibility(false);
		Meshes.Add(PM);
	}
}

void ADragonHuntNetPool::Draw(int32 Slot, const FHuntNet* Net)
{
	if (!Meshes.IsValidIndex(Slot) || !Meshes[Slot]) return;
	UProceduralMeshComponent* PM = Meshes[Slot];
	if (!Net || Net->State == EHuntNetState::Free)
	{
		if (PM->IsVisible()) PM->SetVisibility(false);
		return;
	}

	// The net as cords (playtest round 2: a square grid read as a racquet or a ladder): a DIAMOND mesh, the
	// cords running on the diagonals of the node grid, plus the sinker rim round the edge. Each cord between
	// two knots is drawn as two segments with its middle sagged 4 % of its length (a cord hangs, it is not a
	// wire), as a thin ribbon lying in the net's surface, both faces. The layout (which knots, in what order)
	// is fixed, so it is built once; all buffers are reused (game thread only): a frame allocates nothing.
	struct FCordPt { float U, V; bool bKnot; };
	static TArray<TArray<FCordPt>> Lines;      // per cord line: its points in node-grid space (0..N-1)
	static TArray<bool> LineIsRim;
	static int32 NumPts = 0;
	static TArray<FVector> V;
	static TArray<FVector> Nm;
	static TArray<FVector2D> UV;
	static TArray<int32> Tri;
	static const TArray<FLinearColor> NoColours;
	static const TArray<FProcMeshTangent> NoTangents;
	if (Lines.Num() == 0)
	{
		const float E = (float)(N - 1);
		constexpr int32 PerFamily = 13;          // cords each way: the diamond mesh across a 6 m net is ~45 cm
		const float Step = 2.f * E / (PerFamily + 1);
		const float KnotStep = Step * 0.5f;      // knots where the two families cross
		auto AddLine = [&](float C, bool bDiff)
		{
			// bDiff: U - V = C; else U + V = C. Clipped to the square [0, E]^2 (the disc's interior).
			const float T0 = bDiff ? FMath::Max(0.f, C) : FMath::Max(0.f, C - E);
			const float T1 = bDiff ? FMath::Min(E, E + C) : FMath::Min(E, C);
			if (T1 - T0 < 0.2f) return;
			TArray<FCordPt>& L = Lines.AddDefaulted_GetRef();
			LineIsRim.Add(false);
			const int32 K = FMath::Max(1, FMath::RoundToInt((T1 - T0) / KnotStep));
			for (int32 k = 0; k <= K; ++k)
			{
				for (int32 h = 0; h < (k < K ? 2 : 1); ++h)
				{
					const float T = T0 + (T1 - T0) * (k + 0.5f * h) / K;
					L.Add({ T, bDiff ? T - C : C - T, h == 0 });
				}
			}
		};
		for (int32 k = 1; k <= PerFamily; ++k)
		{
			AddLine(-E + k * Step, true);
			AddLine(k * Step, false);
		}
		// The sinker rim: round the square's edge (the disc's rim), knots every node.
		{
			TArray<FCordPt>& L = Lines.AddDefaulted_GetRef();
			LineIsRim.Add(true);
			const float Corners[5][2] = { { 0.f, 0.f }, { E, 0.f }, { E, E }, { 0.f, E }, { 0.f, 0.f } };
			for (int32 c = 0; c < 4; ++c)
				for (int32 k = 0; k < N - 1; ++k)
					for (int32 h = 0; h < 2; ++h)
					{
						const float T = (k + 0.5f * h) / (N - 1);
						L.Add({ FMath::Lerp(Corners[c][0], Corners[c + 1][0], T), FMath::Lerp(Corners[c][1], Corners[c + 1][1], T), h == 0 });
					}
			L.Add({ 0.f, 0.f, true });
		}
		NumPts = 0;
		for (const TArray<FCordPt>& L : Lines) NumPts += L.Num();
		const int32 VertsPerFace = NumPts * 2;
		UV.SetNumUninitialized(VertsPerFace * 2);
		Tri.Reserve(NumPts * 12);
		for (int32 Face = 0; Face < 2; ++Face)
		{
			int32 Base = Face * VertsPerFace;
			for (const TArray<FCordPt>& L : Lines)
			{
				for (int32 k = 0; k < L.Num(); ++k)
				{
					const int32 B = Base + k * 2;
					UV[B] = FVector2D((double)k / FMath::Max(1, L.Num() - 1), 0.0);
					UV[B + 1] = FVector2D((double)k / FMath::Max(1, L.Num() - 1), 1.0);
					if (k == L.Num() - 1) continue;
					const int32 A0 = B, A1 = B + 1, B0 = B + 2, B1 = B + 3;
					if (Face == 0) Tri.Append({ A0, B0, A1, A1, B0, B1 });
					else Tri.Append({ A0, A1, B0, A1, B1, B0 });   // the back face winds the other way
				}
				Base += L.Num() * 2;
			}
		}
	}
	const int32 VertsPerFace = NumPts * 2;
	V.SetNumUninitialized(VertsPerFace * 2, EAllowShrinking::No);
	Nm.SetNumUninitialized(VertsPerFace * 2, EAllowShrinking::No);

	// Bilinear over the nodes (burning: the cords shrivel toward the middle as they go).
	const FVector C = Net->CentreM;
	const double Shrivel = Net->State == EHuntNetState::Burning ? 0.35 * FMath::Clamp(Net->StateT / BurnS, 0.f, 1.f) : 0.0;
	auto At = [Net, &C, Shrivel](float U, float Vv) -> FVector
	{
		const float Uc = FMath::Clamp(U, 0.f, (float)(N - 1)), Vc = FMath::Clamp(Vv, 0.f, (float)(N - 1));
		const int32 I0 = FMath::Min((int32)Uc, N - 2), J0 = FMath::Min((int32)Vc, N - 2);
		const double Ta = Uc - I0, Tb = Vc - J0;
		const FVector P00 = Net->Nodes[Idx(I0, J0)].P, P10 = Net->Nodes[Idx(I0 + 1, J0)].P;
		const FVector P01 = Net->Nodes[Idx(I0, J0 + 1)].P, P11 = Net->Nodes[Idx(I0 + 1, J0 + 1)].P;
		return FMath::Lerp(FMath::Lerp(FMath::Lerp(P00, P10, Ta), FMath::Lerp(P01, P11, Ta), Tb), C, Shrivel);
	};

	// Cords 0.8 cm near (playtest round 2: 1.5 cm read as rope); farther off a cord holds about 1.3 px (a
	// 90 deg view at 1600 px: 0.0016 m per metre), so the mesh still reads on a wing at 30 m and in the air
	// at 100 m instead of breaking into dots. The sinker line 1.8x.
	const double CamD = FVector::Dist(GNetCamM, C);
	const double HalfW = 0.5 * FMath::Clamp(0.0016 * CamD, 0.008, 0.25);
	const bool bOpen = Net->State != EHuntNetState::Flight;
	int32 Base = 0;
	for (int32 Li = 0; Li < Lines.Num(); ++Li)
	{
		const TArray<FCordPt>& L = Lines[Li];
		const int32 Np = L.Num();
		// Positions first (knots on the surface, the mid-points sagged), then ribbons across them.
		static TArray<FVector> Pts;
		Pts.SetNumUninitialized(Np, EAllowShrinking::No);
		for (int32 k = 0; k < Np; ++k) Pts[k] = At(L[k].U, L[k].V);
		if (bOpen)
			for (int32 k = 1; k < Np - 1; ++k)
				if (!L[k].bKnot)
				{
					const double Seg = FVector::Dist(Pts[k - 1], Pts[k + 1]);
					Pts[k].Z -= 0.04 * Seg;
				}
		const double W = HalfW * (LineIsRim[Li] ? 1.8 : 1.0) * M;
		for (int32 k = 0; k < Np; ++k)
		{
			const FVector& P = Pts[k];
			const FVector Along = (Pts[FMath::Min(k + 1, Np - 1)] - Pts[FMath::Max(k - 1, 0)]);
			// The net's surface normal near this point: from the grid's local spread.
			const FVector Du = At(L[k].U + 0.5f, L[k].V) - At(L[k].U - 0.5f, L[k].V);
			const FVector Dv = At(L[k].U, L[k].V + 0.5f) - At(L[k].U, L[k].V - 0.5f);
			FVector Surf = FVector::CrossProduct(Du, Dv).GetSafeNormal();
			if (Surf.IsNearlyZero()) Surf = Net->UpM;
			FVector SideV = FVector::CrossProduct(Along, Surf).GetSafeNormal();
			if (SideV.IsNearlyZero()) SideV = Du.GetSafeNormal();
			const FVector Rel = (P - C) * M;
			const FVector Wv = SideV * W;
			const int32 B = Base + k * 2;
			V[B] = Rel - Wv;
			V[B + 1] = Rel + Wv;
			V[VertsPerFace + B] = V[B];
			V[VertsPerFace + B + 1] = V[B + 1];
			Nm[B] = Nm[B + 1] = Surf;
			Nm[VertsPerFace + B] = Nm[VertsPerFace + B + 1] = -Surf;
		}
		Base += Np * 2;
	}

	PM->SetWorldLocationAndRotation(C * M, FRotator::ZeroRotator);
	if (PM->GetNumSections() == 0)
		PM->CreateMeshSection_LinearColor(0, V, Tri, Nm, UV, NoColours, NoTangents, false);
	else
		PM->UpdateMeshSection_LinearColor(0, V, Nm, UV, NoColours, NoTangents);

	// Tarred hemp, brown-black; a burning net chars toward black. One dynamic material per slot.
	UMaterialInstanceDynamic* MID = Cast<UMaterialInstanceDynamic>(PM->GetMaterial(0));
	if (!MID && NetMaterial)
	{
		MID = UMaterialInstanceDynamic::Create(NetMaterial, this);
		PM->SetMaterial(0, MID);
	}
	if (MID)
	{
		const float Char = Net->State == EHuntNetState::Burning ? FMath::Clamp(Net->StateT / BurnS, 0.f, 1.f) : 0.f;
		// Dark tar, albedo about 0.04 (it was 0.06-0.085 and read pale against his wing).
		MID->SetVectorParameterValue(TEXT("Color"), FMath::Lerp(FLinearColor(0.048f, 0.036f, 0.024f), FLinearColor(0.016f, 0.012f, 0.009f), Char));
	}
	if (!PM->IsVisible()) PM->SetVisibility(true);
}
