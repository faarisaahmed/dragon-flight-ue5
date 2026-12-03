#include "Core/DragonFireCore.h"

#include <algorithm>
#include <cmath>

namespace DragonCore
{
	namespace Fire
	{
		namespace
		{
			double Clamp01(double V) { return std::isfinite(V) ? std::min(1.0, std::max(0.0, V)) : 0.0; }
		}

		const char* StateName(CellState S)
		{
			switch (S)
			{
			case CellState::Unburnt: return "unburnt";
			case CellState::Burning: return "burning";
			case CellState::Burnt: return "burnt";
			default: return "?";
			}
		}

		void Grid::Init(double OriginX, double OriginY, int InNx, int InNy, const Params& InP)
		{
			P = InP;
			if (!(P.CellM > 1.0)) P.CellM = 64.0;
			if (!(P.MaxStepS > 0.01)) P.MaxStepS = 0.25;
			Ox = std::isfinite(OriginX) ? OriginX : 0.0;
			Oy = std::isfinite(OriginY) ? OriginY : 0.0;
			Nx = std::max(1, InNx);
			Ny = std::max(1, InNy);
			Cells.assign(static_cast<size_t>(Nx * Ny), Cell());
			HeatAdd.assign(Cells.size(), 0.0);
			WatchIndex = -1;
			bWatchedReached = false;
			PutOutCount = 0;
		}

		void Grid::SetCell(int Ix, int Iy, double Fuel, double Wet)
		{
			if (Ix < 0 || Iy < 0 || Ix >= Nx || Iy >= Ny) return;
			Cell& C = Cells[static_cast<size_t>(Index(Ix, Iy))];
			C = Cell();
			C.Fuel = Clamp01(Fuel);
			C.Wet = Clamp01(Wet);
			C.Damp = C.Wet;
		}

		bool Grid::CellAt(double X, double Y, int& OutIx, int& OutIy) const
		{
			if (!std::isfinite(X) || !std::isfinite(Y)) return false;
			OutIx = static_cast<int>(std::floor((X - Ox) / P.CellM));
			OutIy = static_cast<int>(std::floor((Y - Oy) / P.CellM));
			return OutIx >= 0 && OutIy >= 0 && OutIx < Nx && OutIy < Ny;
		}

		Vec3 Grid::CellCentre(int I) const
		{
			if (I < 0 || I >= Num()) return Vec3();
			return Vec3(Ox + (I % Nx + 0.5) * P.CellM, Oy + (I / Nx + 0.5) * P.CellM, 0.0);
		}

		bool Grid::Ignite(double X, double Y, double Flame)
		{
			int Ix, Iy;
			if (!CellAt(X, Y, Ix, Iy)) return false;
			Cell& C = Cells[static_cast<size_t>(Index(Ix, Iy))];
			if (C.S != CellState::Unburnt || C.Fuel <= 0.02 || C.Wet >= P.WetBlock) return false;
			C.S = CellState::Burning;
			C.Flame = std::max(0.08, Clamp01(Flame));
			C.Heat = 1.0;
			if (Index(Ix, Iy) == WatchIndex) bWatchedReached = true;
			return true;
		}

		void Grid::Watch(double X, double Y)
		{
			int Ix, Iy;
			WatchIndex = CellAt(X, Y, Ix, Iy) ? Index(Ix, Iy) : -1;
		}

		void Grid::Tick(double Dt, const Env& E, std::vector<Event>* Out)
		{
			if (!std::isfinite(Dt) || Dt <= 0.0 || Cells.empty()) return;
			Dt = std::min(Dt, 30.0);
			const int N = std::max(1, static_cast<int>(std::ceil(Dt / P.MaxStepS)));
			const double H = Dt / N;
			for (int k = 0; k < N; ++k) Step(H, E, Out);
		}

		void Grid::Step(double H, const Env& E, std::vector<Event>* Out)
		{
			const double Wx = std::isfinite(E.WindX) ? E.WindX : 0.0, Wy = std::isfinite(E.WindY) ? E.WindY : 0.0;
			const double Rain = Clamp01(E.Rain01);
			std::fill(HeatAdd.begin(), HeatAdd.end(), 0.0);
			// 1) the burning cells heat their neighbours (the wind pushes it one way)
			for (int Iy = 0; Iy < Ny; ++Iy)
				for (int Ix = 0; Ix < Nx; ++Ix)
				{
					const Cell& B = Cells[static_cast<size_t>(Index(Ix, Iy))];
					if (B.S != CellState::Burning || B.Flame <= 0.0) continue;
					for (int dy = -1; dy <= 1; ++dy)
						for (int dx = -1; dx <= 1; ++dx)
						{
							if (!dx && !dy) continue;
							const int Jx = Ix + dx, Jy = Iy + dy;
							if (Jx < 0 || Jy < 0 || Jx >= Nx || Jy >= Ny) continue;
							const Cell& C = Cells[static_cast<size_t>(Index(Jx, Jy))];
							if (C.S != CellState::Unburnt || C.Fuel <= 0.02) continue;
							const double Diag = (dx && dy) ? P.DiagK : 1.0;
							const double L = (dx && dy) ? 1.41421356 : 1.0;
							const double Along = (dx * Wx + dy * Wy) / L;
							const double WindMul = std::max(P.MinWindMul, 1.0 + P.WindK * Along);
							HeatAdd[static_cast<size_t>(Index(Jx, Jy))] += H * P.SpreadPerS * B.Flame * WindMul * Diag * (1.0 - C.Wet) * std::min(1.0, C.Fuel * 1.6);
						}
				}
			// 2) every cell: rain, drying, catching, burning
			for (int I = 0; I < Num(); ++I)
			{
				Cell& C = Cells[static_cast<size_t>(I)];
				if (Rain > 0.02) C.Wet = Clamp01(C.Wet + Rain * P.RainWetPerS * H);
				else C.Wet = std::max(C.Damp, Clamp01(C.Wet - P.DryPerS * H * (C.S == CellState::Burning ? 6.0 : 1.0)));
				switch (C.S)
				{
				case CellState::Unburnt:
					C.Heat = Clamp01(C.Heat + HeatAdd[static_cast<size_t>(I)] - (HeatAdd[static_cast<size_t>(I)] > 0.0 ? 0.0 : H * 0.01));
					if (C.Heat >= 1.0 && C.Wet < P.WetBlock && C.Fuel > 0.02)
					{
						C.S = CellState::Burning;
						C.Flame = 0.12;
						if (Out) Out->push_back({ Event::Kind::Ignited, I });
						if (I == WatchIndex && !bWatchedReached)
						{
							bWatchedReached = true;
							if (Out) Out->push_back({ Event::Kind::Reached, I });
						}
					}
					break;
				case CellState::Burning:
				{
					const double Peak = std::min(1.0, C.Fuel * 1.5 + 0.1) * std::max(0.0, 1.0 - 1.05 * C.Wet);
					C.Flame = Clamp01(C.Flame + (Peak - C.Flame) * std::min(1.0, H / P.RiseS));
					C.Fuel = Clamp01(C.Fuel - H * C.Flame / P.BurnS);
					if (C.Fuel <= 0.02)
					{
						C.S = CellState::Burnt;
						C.Flame = 0.0;
						C.Fuel = 0.0;
						if (Out) Out->push_back({ Event::Kind::BurntOut, I });
					}
					else if (C.Flame < P.OutFlame * 0.5)
					{
						// soaked by the rain down to nothing
						C.S = CellState::Unburnt;
						C.Flame = 0.0;
						C.Heat = 0.0;
						if (Out) Out->push_back({ Event::Kind::PutOut, I });
					}
					break;
				}
				default: break;
				}
			}
		}

		void Grid::KnockDown(int I, double By, std::vector<Event>* Out)
		{
			Cell& C = Cells[static_cast<size_t>(I)];
			if (C.S != CellState::Burning) return;
			C.Flame = Clamp01(C.Flame - By);
			if (C.Flame < P.OutFlame)
			{
				C.S = CellState::Unburnt;
				C.Flame = 0.0;
				C.Heat = 0.0;
				++PutOutCount;
				if (Out) Out->push_back({ Event::Kind::PutOut, I });
			}
		}

		void Grid::Douse(double X, double Y, double RadiusM, double Water, std::vector<Event>* Out)
		{
			if (!std::isfinite(X) || !std::isfinite(Y) || !std::isfinite(Water) || Water <= 0.0) return;
			const double R = std::max(1.0, std::isfinite(RadiusM) ? RadiusM : 1.0) + P.CellM * 0.5;
			for (int I = 0; I < Num(); ++I)
			{
				const Vec3 C0 = CellCentre(I);
				const double D = std::hypot(C0.X - X, C0.Y - Y);
				if (D > R) continue;
				const double K = 1.0 - 0.5 * D / R;
				Cell& C = Cells[static_cast<size_t>(I)];
				C.Wet = Clamp01(C.Wet + Water * K * P.DouseWetK);
				C.Heat = Clamp01(C.Heat - Water * K);
				KnockDown(I, Water * K * P.DouseFlameK, Out);
			}
		}

		void Grid::Smother(double X, double Y, double RadiusM, double Strength, double Dt, std::vector<Event>* Out)
		{
			if (!std::isfinite(X) || !std::isfinite(Y) || !std::isfinite(Dt) || Dt <= 0.0) return;
			const double S = Clamp01(Strength);
			if (S <= 0.0) return;
			const double R = std::max(1.0, std::isfinite(RadiusM) ? RadiusM : 1.0) + P.CellM * 0.5;
			for (int I = 0; I < Num(); ++I)
			{
				const Vec3 C0 = CellCentre(I);
				const double D = std::hypot(C0.X - X, C0.Y - Y);
				if (D > R) continue;
				KnockDown(I, S * Dt * P.SmotherFlameK * (1.0 - 0.5 * D / R), Out);
			}
		}

		int Grid::CountBurning() const
		{
			int N = 0;
			for (const Cell& C : Cells) N += C.S == CellState::Burning ? 1 : 0;
			return N;
		}

		int Grid::CountBurnt() const
		{
			int N = 0;
			for (const Cell& C : Cells) N += C.S == CellState::Burnt ? 1 : 0;
			return N;
		}

		double Grid::FlameAt(double X, double Y) const
		{
			int Ix, Iy;
			if (!CellAt(X, Y, Ix, Iy)) return 0.0;
			const Cell& C = Cells[static_cast<size_t>(Index(Ix, Iy))];
			return C.S == CellState::Burning ? C.Flame : 0.0;
		}

		double Grid::MaxFlame() const
		{
			double M = 0.0;
			for (const Cell& C : Cells) if (C.S == CellState::Burning) M = std::max(M, C.Flame);
			return M;
		}
	}
}
