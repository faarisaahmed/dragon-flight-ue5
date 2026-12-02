#include "Core/DragonForageCore.h"

// Herring shoals (DragonForageCore.h; Docs/Design/IMPL_M4.md §4).

namespace DragonCore
{
	namespace Forage
	{
		Vec3 ShoalField::PositionAt(int I, double TimeS) const
		{
			if (I < 0 || I >= Num()) return Vec3();
			const Shoal& S = Shoals[static_cast<size_t>(I)];
			// A slow figure-of-eight round the spot: fish do not swim in circles, and a loop keeps them near it.
			const double Per = S.PeriodS > 1.0 ? S.PeriodS : 1.0;
			const double A = 2.0 * Pi * (S.Phase + TimeS / Per);
			return Vec3(S.SpotM.X + S.WanderM * std::sin(A), S.SpotM.Y + 0.5 * S.WanderM * std::sin(2.0 * A), 0.0);
		}

		int ShoalField::IndexAt(const Vec3& PosM, double TimeS, double SlackM) const
		{
			int Best = -1;
			double BestD = 1e30;
			for (int i = 0; i < Num(); ++i)
			{
				const Vec3 C = PositionAt(i, TimeS);
				const double D = Dist2D(C, PosM);
				if (D <= Shoals[static_cast<size_t>(i)].RadiusM + SlackM && D < BestD) { Best = i; BestD = D; }
			}
			return Best;
		}

		int ShoalField::TakeCatch(int I)
		{
			if (I < 0 || I >= Num()) return 0;
			Shoal& S = Shoals[static_cast<size_t>(I)];
			if (S.Fish < 1.0) return 0;
			S.Fish -= 1.0;
			return 1;
		}

		void ShoalField::Tick(double Dt)
		{
			if (Dt <= 0.0) return;
			for (Shoal& S : Shoals)
			{
				S.Fish += S.RecoverPerS * Dt;
				if (S.Fish > S.MaxFish) S.Fish = S.MaxFish;
			}
		}

		uint32_t Hash(const std::string& S)
		{
			uint32_t H = 2166136261u;
			for (const char C : S)
			{
				H ^= static_cast<uint8_t>(C);
				H *= 16777619u;
			}
			return H;
		}

		const std::vector<std::string>& DefaultPick()
		{
			static const std::vector<std::string> Pick = { "isle_hagey", "isle_vardey", "isle_skarfasker", "isle_lundr", "isle_saetrey", "isle_hjallnes", "isle_grasey" };
			return Pick;
		}

		void SeedCoastal(const std::vector<Isle>& Isles, const std::vector<std::string>& Pick, const Lift::HeightQuery& H,
			double MinDepthM, std::vector<Shoal>& Out)
		{
			Out.clear();
			{
				// Síldargrunn, "the herring shallows" (STORY_BIBLE §4: the fishing dive, where Tóki first sees him).
				Shoal S;
				S.Id = "shoal_sildargrunn";
				S.SpotM = Vec3(9360.0, 10440.0, 0.0);
				S.RadiusM = 110.0;
				S.WanderM = 150.0;
				S.Fish = S.MaxFish = 2000.0;
				S.RecoverPerS = 1.0;
				Out.push_back(S);
			}
			for (const std::string& Id : Pick)
			{
				const Isle* Is = nullptr;
				for (const Isle& I : Isles) if (I.Id == Id) { Is = &I; break; }
				if (!Is) continue;
				const uint32_t Hh = Hash(Id);
				const double A = 2.0 * Pi * static_cast<double>(Hh % 3600u) / 3600.0;
				const double Dx = std::cos(A), Dy = std::sin(A);
				for (double R = 1.05 * Is->RadiusM; R <= 2.5 * Is->RadiusM; R += 50.0)
				{
					const double X = Is->X + Dx * R, Y = Is->Y + Dy * R;
					if (H.HeightAt(X, Y) > -MinDepthM) continue;
					Shoal S;
					S.Id = "shoal_" + Id;
					// 150 m further out than the first deep water: the wander stays off the rocks.
					S.SpotM = Vec3(X + Dx * 150.0, Y + Dy * 150.0, 0.0);
					S.Phase = static_cast<double>((Hh >> 12) % 1000u) / 1000.0;
					S.PeriodS = 700.0 + static_cast<double>((Hh >> 4) % 400u);
					Out.push_back(S);
					break;
				}
			}
		}
	}
}
