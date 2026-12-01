#pragma once

// UE-free (see DragonCoreTypes.h). M3 Tier 2 (IMPL_M3 §6.4, optional): a few analytic edits to the
// baked terrain around Varðvík, applied IN MEMORY wherever a heightmap is read, so no heightmap is
// ever regenerated or duplicated on disk (STORY_BIBLE §4.2: lower the west headland to a turf
// skerry, lower Klakkr's saddle, level a shelf for the moved Fjallskáli).
//
//   Data/World/TerrainPatches.json   written by Tools/WorldBake/vardvik_layout.py
//   Tools/WorldBake/terrain_patch.py the Python twin (places.py, map_ink.py, settlements.py use it)
//
// Readers that apply it (when the file exists): the builder's landscape import (BuildLevel), the
// game's CPU height (UDragonWorldSubsystem::LoadHeightmap) and the Python tools. The two
// implementations are checked against each other by Tests/Core/test_terrain_patch.cpp, which
// reads Data/World/terrain_patch_cases.json written by terrain_patch.py --cases.
//
// {
//   "version": 1,
//   "ops": [
//     { "op": "lower_disc",   "x": -205, "z": -1480, "r": 40, "blend": 25, "to": 3.0 },
//     { "op": "lower_capsule","ax": 330, "az": -2085, "bx": 430, "bz": -2110, "r": 45, "blend": 30, "to": 70.0 },
//     { "op": "flatten_rect", "x": -320, "z": -2790, "hx": 34, "hz": 24, "yaw": 0.0, "blend": 20, "to": 190.0 }
//   ]
// }
//   lower_disc / lower_capsule: h' = min(h, lerp(to, h, s)), s = smoothstep(0, 1, (d - r) / blend)
//                               (never raises the ground)
//   flatten_rect:               h' = lerp(to, h, s) with d = the distance outside the yawed rectangle
//                               (raises or lowers: a shelf cut into the slope and built out over it)
// Coordinates are World.json's (web x, z metres); heights metres. Ops apply in order.

#include <string>
#include <vector>

namespace DragonCore
{
	class Json;

	namespace TerrainPatch
	{
		enum class OpKind : unsigned char { LowerDisc, LowerCapsule, FlattenRect };

		struct Op
		{
			OpKind Kind = OpKind::LowerDisc;
			double X = 0.0, Z = 0.0;            // disc / rect centre, capsule end A
			double BX = 0.0, BZ = 0.0;          // capsule end B
			double R = 0.0;                     // disc / capsule radius
			double HX = 0.0, HZ = 0.0;          // rect half-extents
			double YawRad = 0.0;                // rect yaw (web convention)
			double Blend = 10.0;
			double To = 0.0;
		};

		struct Patch
		{
			std::vector<Op> Ops;
			/** Bounding box of everything any op can touch (web x/z): readers skip work outside it. */
			double MinX = 0.0, MinZ = 0.0, MaxX = 0.0, MaxZ = 0.0;
			bool IsEmpty() const { return Ops.empty(); }
		};

		bool FromJson(const Json& J, Patch& Out, std::string* OutError = nullptr);

		/** The patched height (metres) at web (x, z) given the baked height H there. */
		double Apply(const Patch& P, double X, double Z, double H);

		/**
		 * Patches a whole N x N heightmap of uint16 samples in place (the r16 encoding:
		 * metres = (v - 32768) / 128 * ZScalePercent / 100; vertex i at x = -S/2 + i * S / (N - 1)).
		 * Only rows and columns inside the patch's bounds are visited.
		 */
		void ApplyToR16(const Patch& P, unsigned short* Samples, int N, double WorldSizeM, double ZScalePercent);
	}
}
