#pragma once

// UE-free (see DragonCoreTypes.h). Heather fire (ROADMAP M8 "Heather fire spread (a 64 m grid)"; STORY_BIBLE §8 VI beat 0
// "the turf-cutters fire the heather round him with tar-brands ... the fire then runs on as a heather-fire event that he can
// put out or leave"; §9 "Put out a heather fire on Mýrey ... with sea spray and lake dives before it reaches the turf roofs";
// IMPL_M8 §2).
//
// A grid of 64 m cells, each with fuel (dry heather 1, peat bank 0.6, bog 0.2, rock or water 0) and wetness (0..1).
//   Unburnt   heats up from its burning neighbours: each burning neighbour adds SpreadPerS x its flame x the wind's push
//             (1 + WindK x the wind speed along the neighbour->cell direction, never below MinWindMul) x (1 - wet), diagonals
//             x DiagK; at Heat 1 (and drier than WetBlock) it catches.
//   Burning   the flame grows toward its fuel's peak over RiseS (a wet cell burns lower), eats fuel over BurnS; out of fuel it
//             is Burnt. Put out (flame under OutFlame by his dousing or smothering) it is Unburnt again, wet, with what fuel is
//             left: it can catch again once it dries, so a fire is put out by working its front, not one cell.
//   Burnt     black heather: never again in this fire.
// The dragon's counters: Douse (water shaken down from wet wings or spilled from a creel: wets the cells and knocks the
// flame down) and Smother (wing-beat downwash pressed low over the flames: knocks the flame down, no water). Rain wets
// every cell. Each Tick sub-steps at MaxStepS or less, so a frame of a third of a second gives the same fire as 60 fps.
// Deterministic: no randomness. Positions in metres (UE axes: X east, Y south).

#include "Core/DragonCoreTypes.h"
#include <cstdint>
#include <vector>

namespace DragonCore
{
	namespace Fire
	{
		enum class CellState : uint8_t { Unburnt, Burning, Burnt, Count };
		const char* StateName(CellState S);

		struct Cell
		{
			double Fuel = 0.0;      // 0..1 (what is left to burn)
			double Wet = 0.0;       // 0..1
			double Damp = 0.0;      // the ground's own wetness (a bog's): drying never goes below it
			double Heat = 0.0;      // 0..1 preheat from burning neighbours (catches at 1)
			double Flame = 0.0;     // 0..1 while Burning
			CellState S = CellState::Unburnt;
		};

		struct Params
		{
			double CellM = 64.0;
			double SpreadPerS = 0.012;   // heat a cell gets each second from one full-flame neighbour, no wind
			double WindK = 0.16;         // per m/s of wind along the spread direction
			double MinWindMul = 0.12;    // upwind it still creeps
			double DiagK = 0.7071;
			double RiseS = 8.0;          // flame toward its peak
			double BurnS = 120.0;        // seconds of full flame to eat a full cell
			double WetBlock = 0.55;      // wetter than this does not catch
			double DryPerS = 1.0 / 900.0;
			double RainWetPerS = 1.0 / 45.0;
			double DouseWetK = 1.4;      // wet added per unit of water
			double DouseFlameK = 2.2;    // flame knocked down per unit of water
			double SmotherFlameK = 0.42; // flame knocked down per second of full downwash
			double OutFlame = 0.05;
			double MaxStepS = 0.25;
		};

		struct Env
		{
			double WindX = 0.0, WindY = 0.0;   // m/s, the way the wind blows TO
			double Rain01 = 0.0;
		};

		struct Event
		{
			enum class Kind : uint8_t { Ignited, PutOut, BurntOut, Reached };
			Kind What = Kind::Ignited;
			int CellIndex = -1;
		};

		class Grid
		{
		public:
			void Init(double OriginX, double OriginY, int Nx, int Ny, const Params& P = Params());
			/** Fuel and wetness for one cell (0 fuel: rock, water, the bare peat bank cut to the clay); Wet is also its floor (a bog stays wet). */
			void SetCell(int Ix, int Iy, double Fuel, double Wet);
			bool CellAt(double X, double Y, int& OutIx, int& OutIy) const;
			int Index(int Ix, int Iy) const { return Iy * Nx + Ix; }
			Vec3 CellCentre(int Index) const;
			/** A tar-brand, a spark, a lightning stroke: catches at once (if it has fuel and is not soaked). */
			bool Ignite(double X, double Y, double Flame = 0.35);
			/** A cell to watch (the turf roofs): an event Reached when it first catches. */
			void Watch(double X, double Y);
			void Tick(double Dt, const Env& E, std::vector<Event>* Out = nullptr);
			/** Water shaken or spilled over a disc (metres); Water in "cell-loads" (a soaked dragon's pass ~0.5). */
			void Douse(double X, double Y, double RadiusM, double Water, std::vector<Event>* Out = nullptr);
			/** Downwash over a disc for Dt seconds at Strength 0..1. */
			void Smother(double X, double Y, double RadiusM, double Strength, double Dt, std::vector<Event>* Out = nullptr);

			int CountBurning() const;
			int CountBurnt() const;
			bool IsOut() const { return CountBurning() == 0; }
			bool WatchedReached() const { return bWatchedReached; }
			double FlameAt(double X, double Y) const;
			double MaxFlame() const;
			int GetNx() const { return Nx; }
			int GetNy() const { return Ny; }
			int Num() const { return static_cast<int>(Cells.size()); }
			const Cell& At(int Index) const { return Cells[static_cast<size_t>(Index)]; }
			const Params& GetParams() const { return P; }
			/** Burning cells put out by him (Douse/Smother) since Init. */
			int GetPutOutCount() const { return PutOutCount; }

		private:
			void Step(double H, const Env& E, std::vector<Event>* Out);
			void KnockDown(int I, double By, std::vector<Event>* Out);
			std::vector<Cell> Cells;
			std::vector<double> HeatAdd;
			Params P;
			double Ox = 0.0, Oy = 0.0;
			int Nx = 0, Ny = 0;
			int WatchIndex = -1;
			bool bWatchedReached = false;
			int PutOutCount = 0;
		};
	}
}
