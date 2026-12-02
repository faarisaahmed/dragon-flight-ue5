#pragma once

#include "CoreMinimal.h"

/**
 * What his body and the air do to his flight, as the flight model reads it (ROADMAP M4; C5; SYS_OpenWorld §3.3,
 * §7.5; Docs/Design/IMPL_M4.md §5). Filled every frame by UDragonNeedsComponent::GetFlightInput() and copied by
 * ADragonPawn::TickFlight into FDragonFlightInput::Needs.
 *
 * THE PARITY RULE (as DragonRestraintInput.h's): with a default-constructed input, IsActive() is false and
 * FDragonFlightModel::Update executes exactly the instructions it did before M4: every needs term in Update sits
 * behind `if (bN)` or `&& !(bN && ...)`, so free flight stays BIT-IDENTICAL (the Saved/FlightGolden.txt golden).
 * The component hands out a default input whenever the needs change nothing (a full Wind, dry wings, no lift),
 * and always with -NoNeeds.
 *
 *   UpdraftMS     rising (+) or sinking (-) air at him, m/s: ridge and vent lift minus the wet wings' sink.
 *                 Added to his height in level flight (not to ClimbVel: the climb input and the floor keep
 *                 their meaning), never during a zoom, stall, dive or pull-up.
 *   BurstCap01    0: no burst (Wind spent); < 1: the burst's target speed is Lerp(PEDAL_MAX, BURST_SPEED, cap).
 *   TurboCap01    0: no turbo; < 1: the turbo's target is Lerp(BURST_SPEED, TURBO_SPEED, cap).
 *   ClimbScale01  wet wings: the level-flight climb target (Vertical > 0) is scaled by this.
 */
struct DRAGONFLIGHT_API FDragonNeedsInput
{
	float UpdraftMS = 0.f;
	float BurstCap01 = 1.f;
	float TurboCap01 = 1.f;
	float ClimbScale01 = 1.f;

	bool IsActive() const
	{
		return UpdraftMS != 0.f || BurstCap01 < 1.f || TurboCap01 < 1.f || ClimbScale01 < 1.f;
	}
};
