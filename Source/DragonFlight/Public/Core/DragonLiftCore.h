#pragma once

// UE-free (see DragonCoreTypes.h). Rising air he can soar on (ROADMAP M4; SYS_OpenWorld §7.5; STORY_BIBLE §3.4
// "ridge and vent lift: he soars on the westerly against windward cliffs and on fumarole updrafts").
// UDragonNeedsComponent samples it at the pawn every frame and hands the result to the flight model as
// FDragonNeedsInput::UpdraftMS. Tests/Core/test_lift.cpp; Docs/Design/IMPL_M4.md §3.
//
//   Ridge lift   w = k * U * clamp(Wdir . grad h, 0, MaxSlope) * fade(AGL)
//                - U, Wdir: the wind's speed and direction (ADragonSky::GetWind, horizontal, m/s);
//                - grad h: the ground's gradient sampled UpwindM up the wind from him, by central
//                  differences BaselineM wide, the sea counted flat (h = max(height, 0));
//                - Wdir . grad h > 0 where the ground rises downwind: the windward slope, air forced up;
//                  the lee side gives nothing (no sink: Gentle);
//                - fade: 1 up to AglFullM above the ground, falling to 0 at AglTopM.
//   Vent lift    a fumarole's plume: w = Strength * VentCoreMS * exp(-(r / VentRadiusM)^2) * fade(height),
//                the column leaning downwind (its centre drifts U / PlumeRiseMS metres per metre of rise),
//                nothing below the vent, fading out between 0.6 and 1.0 VentTopM above it.
//                VentHeat01 (for drying and the chill): the same falloff, but only within 80 m above the vent.

#include "Core/DragonCoreTypes.h"
#include <vector>

namespace DragonCore
{
	namespace Lift
	{
		/** Ground height (metres, UE axes) at a point; the sea floor is negative. */
		struct HeightQuery
		{
			virtual ~HeightQuery() = default;
			virtual double HeightAt(double X, double Y) const = 0;
		};

		struct Vent
		{
			Vec3 PosM;                  // the vent's mouth on the ground
			double Strength = 1.0;      // 0.4 .. 1 (ADragonVents)
		};

		struct Params
		{
			double RidgeK = 0.9;
			double UpwindM = 60.0;
			double BaselineM = 30.0;
			double AglFullM = 120.0;
			double AglTopM = 250.0;
			double MaxSlope = 1.2;      // ~50 deg: a cliff deflects the wind, it does not multiply it
			double MaxRidgeMS = 8.0;
			double VentCoreMS = 5.0;
			double VentRadiusM = 70.0;
			double VentTopM = 600.0;
			double PlumeRiseMS = 4.0;
			double VentHeatTopM = 80.0;
			double MaxMS = 10.0;        // total, whatever adds up
		};

		struct Sample
		{
			double RidgeMS = 0.0;
			double VentMS = 0.0;
			double TotalMS = 0.0;
			double SlopeDot = 0.0;      // Wdir . grad h at the upwind sample (unclamped)
			double AglM = 0.0;          // above the ground there (sea flat)
			int VentIndex = -1;         // the vent giving the most lift (or heat), -1 none
			double VentHeat01 = 0.0;
		};

		/** Ridge lift at PosM (metres) for the wind (WindX, WindY) m/s. OutSample's Ridge/Slope/Agl members are filled when given. */
		double RidgeLift(const HeightQuery& H, const Vec3& PosM, double WindX, double WindY, const Params& P, Sample* OutSample = nullptr);
		/** Vent lift at PosM; OutSample's Vent members are filled when given. */
		double VentLift(const std::vector<Vent>& Vents, const Vec3& PosM, double WindX, double WindY, const Params& P, Sample* OutSample = nullptr);
		/** Both, summed and capped at MaxMS. */
		Sample At(const HeightQuery& H, const std::vector<Vent>& Vents, const Vec3& PosM, double WindX, double WindY, const Params& P = Params());
	}
}
