#pragma once

// UE-free (see DragonCoreTypes.h). The herring drive (STORY_BIBLE Ch II beat 2, "herd herring into the cove ...
// fly low passes behind the shoal off Gylta to drive it into the cove"; ROADMAP M5 risk "tuning the herring-drive
// behaviour"; IMPL_M5 §5.2). Tests/Core/test_drive.cpp.
//
// A shoal is a disc in the sea. It shies from him when he is low (AGL <= LowM) and within PushR of its middle:
// it moves straight away from him at up to PushMS, scaled by how close (1 at the middle, 0 at PushR) and by how low
// (full at 0 m, nothing at LowM). Left alone it drifts back toward where it lay at DriftMS. It never moves onto
// water shallower than MinDepthM (the move is cut short, and slides along the shore when it can). It is DRIVEN once
// its middle is within GoalR of the goal (the cove); a driven shoal stays there. So the player has to come round
// behind it (between it and the open sea) and push it in: flying at it from the cove side pushes it out to sea.
// Every step is a bounded displacement (sub-steps of at most 0.1 s), stable at any frame rate.

#include "Core/DragonCoreTypes.h"
#include <functional>

namespace DragonCore
{
	namespace Drive
	{
		struct Params
		{
			double PushR = 140.0;      // m: he moves it from this close
			double LowM = 30.0;        // m above the water: higher passes do nothing
			double PushMS = 7.0;       // m/s at full push
			double DriftMS = 0.6;      // m/s back toward its lying place, when nothing pushes
			double MinDepthM = 3.0;    // never into water shallower than this
			double GoalR = 70.0;       // driven within this of the goal
		};

		struct State
		{
			Vec3 PosM;                 // its middle (Z unused)
			Vec3 HomeM;                // where it lies off Gylta
			Vec3 GoalM;                // the cove
			bool bDriven = false;
			double PushedS = 0.0;      // seconds he has been pushing it (telemetry)
		};

		/** Water depth (m, positive in the sea) at a point. */
		using DepthFn = std::function<double(double X, double Y)>;

		/** One frame. Returns true the frame it becomes driven. */
		bool Step(State& S, const Params& P, const Vec3& DragonM, double DragonAglM, double Dt, const DepthFn& Depth);
		/** 0..1, how hard he pushes it from here (0 when too high or too far). */
		double PushFactor(const State& S, const Params& P, const Vec3& DragonM, double DragonAglM);
	}
}
