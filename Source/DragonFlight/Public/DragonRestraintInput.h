#pragma once

#include "CoreMinimal.h"

/**
 * What holds him, as the flight model reads it (ROADMAP M2; SYS_Hunters §6.2; Docs/Design/IMPL_M2.md §4.3).
 * Filled every frame by UDragonRestraintComponent::GetFlightInput() and copied by ADragonPawn::TickFlight
 * into FDragonFlightInput::Restraint (integrator edit: DragonFlightModel.h includes this header and adds
 * the field; the default value is "nothing").
 *
 * THE PARITY RULE: with a default-constructed input, IsActive() is false and FDragonFlightModel::Update
 * executes exactly the instructions it did before M2: every restraint term in Update sits behind
 * `if (bR)` or `&& !(bR && ...)`, so free flight stays BIT-IDENTICAL (the Saved/FlightGolden.txt golden,
 * 600 fixed 1/60 s steps, IMPL_M2 §8.2).
 *
 * Per-wing lift (SYS_Hunters §6.2):
 *   liftL = 1 - 0.8 WingL, liftR = 1 - 0.8 WingR, Lift = (liftL + liftR) / 2, Asym = liftR - liftL
 *   climb cap   ClimbVel <= CLIMB_RATE_CAP * max(0, (Lift - 0.5) * 2)
 *   forced sink Lift < 0.5: ClimbVel -> -24 * (0.5 - Lift) / 0.5   (<= 24 m/s: under SAFE_CLOSING 26, so a
 *               bound dragon is never hurt by the ground it is dragged to)
 *   speed       Airspeed -> min(Airspeed, 32 + 90 Lift) at SNARE_DRAG
 *   yaw         Heading += Asym * 0.45 * Dt (he spirals toward the bound wing); steer x(0.35 + 0.65 Lift)
 *   roll        target roll += Asym * 0.5
 *   gates       bNoBurst, bNoRoll, bNoKnife, bNoManoeuvre (computed by the restraint component)
 */
struct DRAGONFLIGHT_API FDragonRestraintInput
{
	float WingL = 0.f;          // 0..1 bind on the left wing
	float WingR = 0.f;          // 0..1 bind on the right wing
	float LegBind = 0.f;        // 0..1 (ground only; the flight model ignores it)
	float Drowse = 0.f;         // 0..100 henbane (H2: smoke; always 0 in M2)
	bool bTether = false;       // H3: a harpoon/windlass line (always false in M2)
	FVector AnchorM = FVector::ZeroVector;
	float TetherLen = 0.f;
	bool bNoBurst = false;      // Bind >= 40
	bool bNoRoll = false;       // Bind >= 35
	bool bNoKnife = false;      // any wing > 0.3
	bool bNoManoeuvre = false;  // Lift < 0.7: zoom and dive refused

	bool IsActive() const
	{
		return WingL > 0.f || WingR > 0.f || LegBind > 0.f || Drowse > 0.f || bTether
			|| bNoBurst || bNoRoll || bNoKnife || bNoManoeuvre;
	}
	float LiftL() const { return 1.f - 0.8f * WingL; }
	float LiftR() const { return 1.f - 0.8f * WingR; }
	float Lift() const { return 0.5f * (LiftL() + LiftR()); }
	float Asym() const { return LiftR() - LiftL(); }
};
