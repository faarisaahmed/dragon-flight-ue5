#include "Core/DragonPerchCore.h"
#include "Core/DragonForageCore.h"

#include <cmath>
#include <vector>

// Perch points, the places probe, perch-and-listen (DragonPerchCore.h; Docs/Design/IMPL_M4.md §11.3).

namespace DragonCore
{
	namespace Perch
	{
		namespace
		{
			struct PoolDef { const char* Name; int Size; };
			// Sizes must match Content/UI/Strings/UI/animal.csv (Tests/Core "listen: every pool line exists").
			const PoolDef Pools[] = {
				{ "harbour", 6 },   // Varðvík's boats and racks (the second failed herring year; boys daring Mjóstakkr)
				{ "hall", 5 },      // a hall roof (Fjallskáli: Sǫlvi and the elders)
				{ "croft", 5 },     // farmsteads, crofts, shielings, hamlets (summer-guests; the sheep)
				{ "fowler", 4 },    // Skarfasker's fowlers
				{ "market", 4 },    // Kaupangr
				{ "gaelic", 4 },    // the Gaelic south-west
				{ "tithe", 4 },     // the Tíund's camps and works (overheard orders)
			};
			constexpr int CalmBarks = 8;
			constexpr int AlarmBarks = 6;
		}

		uint32_t PerchKinds()
		{
			return Places::KindBit(Places::Kind::Perch) | Places::KindBit(Places::Kind::Viewpoint);
		}

		const Places::Place* PickPerch(const Places::Index& Idx, const Vec3& PosM, double SpeedMS)
		{
			if (SpeedMS > AssistMaxSpeedMS) return nullptr;
			std::vector<const Places::Place*> Near;
			Idx.Query(PosM.X, PosM.Y, AssistRadiusM, PerchKinds(), Near);
			const Places::Place* Best = nullptr;
			double BestD = 1e18;
			for (const Places::Place* P : Near)
			{
				const double Dz = P->PosM.Z - PosM.Z;
				if (Dz > AssistAboveM || Dz < -AssistBelowM) continue;
				const double D = Dist(P->PosM, PosM);
				if (D < BestD) { BestD = D; Best = P; }
			}
			return Best;
		}

		Vec3 ArcPoint(const Vec3& From, const Vec3& To, double T)
		{
			const double U = Clamp(T, 0.0, 1.0);
			const double S = U * U * (3.0 - 2.0 * U);   // smoothstep: no jerk at either end
			Vec3 P = Lerp(From, To, S);
			P.Z += 2.5 * std::sin(Pi * U) * (From.Z < To.Z + 3.0 ? 1.0 : 0.4);
			return P;
		}

		ProbeResult Probe(const Places::Index& Idx, const Vec3& PosM, double RadiusM)
		{
			ProbeResult R;
			std::vector<const Places::Place*> Near;
			Idx.Query(PosM.X, PosM.Y, RadiusM, Places::AllKinds, Near);
			for (const Places::Place* P : Near)   // nearest first
			{
				const double D = Dist2D(P->PosM, PosM);
				switch (P->K)
				{
				case Places::Kind::Perch: if (!R.Perch) { R.Perch = P; R.PerchM = D; } break;
				case Places::Kind::Viewpoint: if (!R.View) { R.View = P; R.ViewM = D; } if (!R.Perch) { R.Perch = P; R.PerchM = D; } break;
				case Places::Kind::PictureStone: if (!R.Stone) { R.Stone = P; R.StoneM = D; } break;
				case Places::Kind::Cairn: if (!R.Cairn) { R.Cairn = P; R.CairnM = D; } break;
				case Places::Kind::StoryLair: if (!R.Lair) { R.Lair = P; R.LairM = D; } break;
				default: break;
				}
			}
			R.Settlement = Idx.SettlementAt(PosM.X, PosM.Y, 150.0);
			return R;
		}

		const char* PoolFor(const std::string& Id, const std::string& Type, bool bHallRoof)
		{
			if (bHallRoof) return "hall";
			if (Id == "place_skarfasker") return "fowler";
			if (Type == "home_port") return "harbour";
			if (Type == "market") return "market";
			if (Type == "gaelic") return "gaelic";
			if (Type == "camp" || Type == "works") return "tithe";
			if (Type == "hamlet" || Type == "farmstead" || Type == "shieling" || Type == "croft") return "croft";
			return "croft";
		}

		int PoolSize(const std::string& Pool)
		{
			for (const PoolDef& P : Pools) if (Pool == P.Name) return P.Size;
			return 0;
		}

		std::string LineKey(const std::string& Pool, int N) { return "ui.listen." + Pool + "." + std::to_string(N); }
		int BarkSize(bool bAlarm) { return bAlarm ? AlarmBarks : CalmBarks; }
		std::string BarkKey(bool bAlarm, int N) { return std::string("ui.bark.") + (bAlarm ? "alarm." : "calm.") + std::to_string(N); }

		int BeatLine(const std::string& PerchId, int64_t Day, int BeatIndex, int LineInBeat, int PoolN)
		{
			if (PoolN <= 0) return 0;
			const uint32_t H = Forage::Hash(PerchId);
			const int64_t Start = static_cast<int64_t>(H % static_cast<uint32_t>(PoolN)) + Day * 2 + BeatIndex * Listener::LinesPerBeat;
			const int64_t N = (Start + LineInBeat) % PoolN;
			return static_cast<int>(N < 0 ? N + PoolN : N) + 1;
		}

		void Listener::Begin(const std::string& InPerchId, const std::string& InPool, int64_t InDay)
		{
			PerchId = InPerchId;
			Pool = InPool;
			Day = InDay;
			StillT = 0.0;
			NextT = 0.0;
			HushS = 0.0;
			Beat = 0;
			InBeat = 0;
			Said = 0;
			bHushed = false;
		}

		Listener::Event Listener::Tick(const ListenFrame& F, std::string& OutKey)
		{
			const double Dt = F.Dt > 0.0 ? F.Dt : 0.0;
			if (PerchId.empty() || !F.bPerched || !F.bListenPerch) { StillT = 0.0; return Event::None; }
			if (HushS > 0.0) { HushS = HushS - Dt > 0.0 ? HushS - Dt : 0.0; if (HushS > 0.0) return Event::None; bHushed = false; StillT = 0.0; }
			// A loud arrival or a loud move up there: the talk stops.
			if (F.Islanders == Approach::Level::Flee && !bHushed)
			{
				bHushed = true;
				HushS = HushHoldS;
				InBeat = 0;
				OutKey = "ui.listen.hush";
				return Event::Hush;
			}
			if (!F.bStill) { StillT = 0.0; return Event::None; }
			StillT += Dt;
			if (StillT < SettleS) return Event::None;
			const int N = PoolSize(Pool);
			if (N <= 0) return Event::None;
			NextT -= Dt;
			if (NextT > 0.0) return Event::None;
			OutKey = LineKey(Pool, BeatLine(PerchId, Day, Beat, InBeat, N));
			++Said;
			if (++InBeat >= LinesPerBeat) { InBeat = 0; ++Beat; NextT = LineEveryS * 3.0; }   // a pause between beats
			else NextT = LineEveryS;
			return Event::Line;
		}

		bool Barker::Tick(double Dt, bool bNear, bool bLowAndSlow, Approach::Level Islanders, std::string& OutKey)
		{
			Since += Dt > 0.0 ? Dt : 0.0;
			const bool bAlarm = Islanders == Approach::Level::Flee;
			// The alarm goes up at once when they bolt; the village's own life only every EveryS.
			const bool bNewAlarm = bAlarm && Last != Approach::Level::Flee;
			Last = Islanders;
			if (!bNear || (!bLowAndSlow && !bNewAlarm)) return false;
			if (!bNewAlarm && Since < EveryS) return false;
			Since = 0.0;
			Seed = Seed * 1664525u + 1013904223u;
			const int N = BarkSize(bAlarm);
			OutKey = BarkKey(bAlarm, static_cast<int>((Seed >> 8) % static_cast<uint32_t>(N)) + 1);
			return true;
		}
	}
}
