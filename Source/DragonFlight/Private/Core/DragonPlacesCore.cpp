#include "Core/DragonPlacesCore.h"

#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include "Core/DragonRegard.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <map>
#include <string>
#include <utility>
#include <vector>

// The places index (DragonPlacesCore.h has the file formats). Everything here is a plain read of the
// three bake files into vectors plus a 500 m hash; the game builds it once and only queries it after.

namespace DragonCore
{
	namespace Places
	{
		namespace
		{
			const char* const PlacesKindNames[static_cast<int>(Kind::Count)] =
			{
				"perch", "viewpoint", "picture_stone", "lair_candidate", "story_lair", "cairn", "landmark"
			};

			struct PlacesFlagName
			{
				const char* Name;
				Flag F;
			};

			const PlacesFlagName PlacesFlagNames[] =
			{
				{ "roof", Flag::Roof }, { "authored", Flag::Authored }, { "wind", Flag::Wind }, { "listen", Flag::Listen },
				{ "lit", Flag::Lit }, { "tithe", Flag::Tithe }, { "gaelic", Flag::Gaelic }
			};

			/** File yaw (radians, web convention) -> UE degrees, the mapping DragonVillage.cpp uses (before its kit offset). */
			double PlacesYawDeg(double YawRad) { return -YawRad * 180.0 / Pi; }

			bool PlacesIsNum(const Json& J) { return J.IsNumber() && std::isfinite(J.AsNumber()); }

			/** Clamped so a silly radius cannot overflow the bucket arithmetic. */
			int64_t PlacesBucketOf(double M)
			{
				const double C = Clamp(M, -1.0e11, 1.0e11);     // |bucket| < 2^31: the key packs two int32
				return static_cast<int64_t>(std::floor(C / BucketM));
			}

			int64_t PlacesBucketKey(int64_t BX, int64_t BY)
			{
				return static_cast<int64_t>((static_cast<uint64_t>(BX) << 32) | (static_cast<uint64_t>(BY) & 0xffffffffull));
			}

			/** [x, z, ...] array entry -> its I-th number, or false. */
			bool PlacesArrNum(const Json& A, size_t I, double& Out)
			{
				const Json& V = A.At(I);
				if (!PlacesIsNum(V)) return false;
				Out = V.AsNumber();
				return true;
			}
		}

		const char* KindName(Kind K)
		{
			const int I = static_cast<int>(K);
			return (I >= 0 && I < static_cast<int>(Kind::Count)) ? PlacesKindNames[I] : "";
		}

		bool KindFromName(const std::string& Name, Kind& Out)
		{
			for (int I = 0; I < static_cast<int>(Kind::Count); ++I)
			{
				if (Name == PlacesKindNames[I])
				{
					Out = static_cast<Kind>(I);
					return true;
				}
			}
			return false;
		}

		bool FlagFromName(const std::string& Name, Flag& Out)
		{
			for (const PlacesFlagName& F : PlacesFlagNames)
			{
				if (Name == F.Name)
				{
					Out = F.F;
					return true;
				}
			}
			return false;
		}

		bool Index::Load(const Json* SettlementsJson, const Json* PlacesJson, const Json& WorldJson, std::string* OutError)
		{
			PlaceList.clear();
			PlotList.clear();
			SettlementList.clear();
			PlaceById.clear();
			SettlementById.clear();
			Buckets.clear();
			WarningCount = 0;

			auto Fail = [&](const char* Why)
			{
				if (OutError) *OutError = Why;
				PlaceList.clear();
				PlotList.clear();
				SettlementList.clear();
				PlaceById.clear();
				SettlementById.clear();
				Buckets.clear();
				return false;
			};

			// --- World.json plots ----------------------------------------------------------------
			const Json& Village = WorldJson.Get("village");
			if (!WorldJson.IsObject() || !Village.IsArray()) return Fail("World.json: no \"village\" array");
			// World index -> PlotList index, so a skipped entry never shifts the settlements' references.
			std::vector<int> WorldToPlot(Village.Size(), -1);
			for (size_t I = 0; I < Village.Size(); ++I)
			{
				const Json& P = Village.At(I);
				if (!P.IsObject() || !PlacesIsNum(P.Get("x")) || !PlacesIsNum(P.Get("z")) || !PlacesIsNum(P.Get("h")))
				{
					++WarningCount;
					continue;
				}
				Plot Out;
				Out.Index = static_cast<int>(I);
				Out.SettlementId = P.Str("settlement");
				Out.Role = P.Str("role");
				Out.Kind = P.Str("kind");
				Out.Mesh = P.Str("mesh");
				Out.LandmarkId = P.Str("landmark");
				Out.PosM = Vec3(P.Num("x"), P.Num("z"), P.Num("h"));
				Out.YawDeg = PlacesYawDeg(P.Num("yaw"));
				Out.Scale = P.Num("s", 1.0);
				Out.bStilt = P.Bool("stilt");
				WorldToPlot[I] = static_cast<int>(PlotList.size());
				PlotList.push_back(Out);
			}

			// --- Settlements.json ----------------------------------------------------------------
			if (SettlementsJson)
			{
				const Json& List = SettlementsJson->Get("settlements");
				if (!SettlementsJson->IsObject() || !List.IsArray()) return Fail("Settlements.json: no \"settlements\" array");
				for (size_t I = 0; I < List.Size(); ++I)
				{
					const Json& S = List.At(I);
					const std::string Id = S.Str("id");
					if (!S.IsObject() || Id.empty() || !PlacesIsNum(S.Get("x")) || !PlacesIsNum(S.Get("z")) || SettlementById.count(Id))
					{
						++WarningCount;
						continue;
					}
					Settlement Out;
					Out.Id = Id;
					Out.IslandId = S.Str("isle");
					Out.Type = S.Str("type");
					Out.CentreM = Vec3(S.Num("x"), S.Num("z"), S.Num("h"));
					Out.RadiusM = std::max(0.0, S.Num("r"));
					// The Regard index is DragonCore::SettlementIds' order by definition; the file's copy is
					// only checked, so a stale bake can never point Regard at the wrong island.
					Out.RegardIndex = SettlementIndex(Id);
					if (static_cast<int64_t>(Out.RegardIndex) != S.Int("regard", -1)) ++WarningCount;
					Out.CairnId = S.Str("cairn");

					const Json& Plots = S.Get("plots");
					for (size_t K = 0; K < Plots.Size(); ++K)
					{
						const Json& V = Plots.At(K);
						const int64_t W = V.AsInt(-1);
						if (!PlacesIsNum(V) || W < 0 || W >= static_cast<int64_t>(WorldToPlot.size()) || WorldToPlot[static_cast<size_t>(W)] < 0)
						{
							++WarningCount;
							continue;
						}
						const int P = WorldToPlot[static_cast<size_t>(W)];
						Plot& Pl = PlotList[static_cast<size_t>(P)];
						// Before vardvik_layout.py tags Varðvík's plots they are listed but untagged: the list decides.
						if (Pl.SettlementId.empty()) Pl.SettlementId = Id;
						else if (Pl.SettlementId != Id) ++WarningCount;
						Out.Plots.push_back(P);
					}

					const Json& Boats = S.Get("boats");
					for (size_t K = 0; K < Boats.Size(); ++K)
					{
						double X = 0.0, Z = 0.0, Yaw = 0.0;
						const Json& B = Boats.At(K);
						if (!PlacesArrNum(B, 0, X) || !PlacesArrNum(B, 1, Z) || !PlacesArrNum(B, 2, Yaw))
						{
							++WarningCount;
							continue;
						}
						Settlement::Boat Mooring;
						Mooring.PosM = Vec3(X, Z, 0.0);     // moorings float on the sea
						Mooring.YawDeg = PlacesYawDeg(Yaw);
						Out.Boats.push_back(Mooring);
					}

					const Json& Paths = S.Get("paths");
					const Json& Nodes = Paths.Get("nodes");
					const Json& Links = Paths.Get("links");
					// A bad node keeps its slot (at the origin) so the links' indices stay right; it is counted.
					for (size_t K = 0; K < Nodes.Size(); ++K)
					{
						const Json& N = Nodes.At(K);
						PathNode Node;
						double X = 0.0, Z = 0.0, H = 0.0;
						if (PlacesArrNum(N, 0, X) && PlacesArrNum(N, 1, Z) && PlacesArrNum(N, 2, H) && N.At(3).IsString())
						{
							Node.PosM = Vec3(X, Z, H);
							Node.Tag = N.At(3).AsString();
						}
						else
						{
							++WarningCount;
							Node.Tag = "path";
						}
						Out.Nodes.push_back(Node);
					}
					const int64_t NodeCount = static_cast<int64_t>(Out.Nodes.size());
					for (size_t K = 0; K < Links.Size(); ++K)
					{
						const Json& L = Links.At(K);
						const int64_t A = L.At(0).AsInt(-1), B = L.At(1).AsInt(-1);
						if (!PlacesIsNum(L.At(0)) || !PlacesIsNum(L.At(1)) || A < 0 || B < 0 || A >= NodeCount || B >= NodeCount || A == B)
						{
							++WarningCount;
							continue;
						}
						Out.Links.emplace_back(static_cast<int>(A), static_cast<int>(B));
					}

					SettlementById[Id] = SettlementList.size();
					SettlementList.push_back(std::move(Out));
				}
			}

			// --- Places.json ---------------------------------------------------------------------
			if (PlacesJson)
			{
				const Json& List = PlacesJson->Get("places");
				if (!PlacesJson->IsObject() || !List.IsArray()) return Fail("Places.json: no \"places\" array");
				for (size_t I = 0; I < List.Size(); ++I)
				{
					const Json& Q = List.At(I);
					const std::string Id = Q.Str("id");
					Kind K = Kind::Perch;
					if (!Q.IsObject() || Id.empty() || !KindFromName(Q.Str("kind"), K) || !PlacesIsNum(Q.Get("x"))
						|| !PlacesIsNum(Q.Get("z")) || PlaceById.count(Id))
					{
						++WarningCount;
						continue;
					}
					Place Out;
					Out.Id = Id;
					Out.K = K;
					Out.PosM = Vec3(Q.Num("x"), Q.Num("z"), Q.Num("h"));
					Out.IslandId = Q.Str("isle");
					Out.YawDeg = PlacesYawDeg(Q.Num("yaw"));
					Out.RadiusM = std::max(0.0, Q.Num("r"));
					Out.ProminenceM = Q.Num("prom");
					Out.NameId = Q.Str("name");
					Out.FireHeightM = Q.Num("fireH", -1.0);
					const Json& Flags = Q.Get("flags");
					for (size_t F = 0; F < Flags.Size(); ++F)
					{
						Flag Fl = Flag::Roof;
						if (FlagFromName(Flags.At(F).AsString(), Fl)) Out.Flags |= static_cast<uint32_t>(Fl);
						else ++WarningCount;       // an unknown flag: the place still loads
					}
					PlaceById[Id] = PlaceList.size();
					PlaceList.push_back(std::move(Out));
				}
			}

			AddRoofPerches();
			for (size_t I = 0; I < PlaceList.size(); ++I)
			{
				const Vec3& P = PlaceList[I].PosM;
				Buckets[PlacesBucketKey(PlacesBucketOf(P.X), PlacesBucketOf(P.Y))].push_back(I);
			}
			if (OutError) OutError->clear();
			return true;
		}

		double RoofRidgeM(const std::string& Kind)
		{
			// kit_norse_sockets.json ridgeH (the a/b variants averaged), then the pre-M3 kinds (DragonHearths.cpp's table).
			static const std::pair<const char*, double> Ridge[] = {
				{ "blackhouse", 3.45 }, { "turfhouse", 4.45 }, { "bothy", 2.7 }, { "stickhall", 7.0 }, { "naust", 3.2 },
				{ "cottage", 4.8 }, { "turf", 3.6 }, { "longhouse", 5.5 }, { "hallhouse", 6.5 }, { "tall", 7.5 }, { "shed", 3.2 } };
			for (const auto& R : Ridge)
				if (Kind == R.first) return R.second;
			return -1.0;
		}

		void Index::AddRoofPerches()
		{
			// M5 (IMPL_M5 §5.6): perch-and-listen on Varðvík's turf roofs (STORY_BIBLE Ch II beat 3). The bake has one
			// roof perch (Fjallskáli's ridge, perch_0601); every house of a home port gets one on its ridge, id
			// "roof_<plot index>", flagged roof + listen and named after its settlement. Skipped where a baked perch
			// already stands within 6 m.
			for (const Settlement& S : SettlementList)
			{
				if (S.Type != "home_port") continue;
				for (int PlotI : S.Plots)
				{
					if (PlotI < 0 || static_cast<size_t>(PlotI) >= PlotList.size()) continue;
					const Plot& P = PlotList[static_cast<size_t>(PlotI)];
					if (P.Role != "house" && P.Role != "hall") continue;
					const double Ridge = RoofRidgeM(P.Kind);
					if (Ridge <= 0.0) continue;
					bool bNear = false;
					for (const Place& Q : PlaceList)
						bNear = bNear || (Q.K == Kind::Perch && Dist2D(Q.PosM, P.PosM) < 6.0);
					if (bNear) continue;
					Place R;
					R.Id = "roof_" + std::to_string(P.Index);
					if (PlaceById.count(R.Id)) continue;
					R.K = Kind::Perch;
					R.PosM = Vec3(P.PosM.X, P.PosM.Y, P.PosM.Z + Ridge * P.Scale);
					R.IslandId = S.IslandId;
					R.YawDeg = P.YawDeg;
					R.RadiusM = 2.0;
					R.NameId = S.Id;
					R.Flags = static_cast<uint32_t>(Flag::Roof) | static_cast<uint32_t>(Flag::Listen);
					PlaceById[R.Id] = PlaceList.size();
					PlaceList.push_back(std::move(R));
				}
			}
		}

		const Place* Index::FindPlace(const std::string& Id) const
		{
			const auto It = PlaceById.find(Id);
			return It == PlaceById.end() ? nullptr : &PlaceList[It->second];
		}

		const Settlement* Index::FindSettlement(const std::string& Id) const
		{
			const auto It = SettlementById.find(Id);
			return It == SettlementById.end() ? nullptr : &SettlementList[It->second];
		}

		const Settlement* Index::SettlementAt(double XM, double YM, double MaxExtraM) const
		{
			const Settlement* Best = nullptr;
			double BestD = 0.0;
			const Vec3 Here(XM, YM, 0.0);
			for (const Settlement& S : SettlementList)
			{
				const double D = Dist2D(Here, S.CentreM);
				if (D > S.RadiusM + MaxExtraM) continue;
				if (!Best || D < BestD)
				{
					Best = &S;
					BestD = D;
				}
			}
			return Best;
		}

		void Index::Query(double XM, double YM, double RadiusM, uint32_t KindMask, std::vector<const Place*>& Out) const
		{
			Out.clear();
			if (RadiusM < 0.0 || PlaceList.empty()) return;
			const Vec3 Here(XM, YM, 0.0);
			std::vector<std::pair<double, size_t>> Hits;
			auto Consider = [&](size_t I)
			{
				const Place& P = PlaceList[I];
				if ((KindMask & KindBit(P.K)) == 0) return;
				const double D = Dist2D(Here, P.PosM);
				if (D <= RadiusM) Hits.emplace_back(D, I);
			};
			const int64_t BX0 = PlacesBucketOf(XM - RadiusM), BX1 = PlacesBucketOf(XM + RadiusM);
			const int64_t BY0 = PlacesBucketOf(YM - RadiusM), BY1 = PlacesBucketOf(YM + RadiusM);
			const double Span = static_cast<double>(BX1 - BX0 + 1) * static_cast<double>(BY1 - BY0 + 1);
			if (Span > static_cast<double>(Buckets.size()))
			{
				// A wide query: walking the filled buckets is cheaper than the empty grid around them.
				for (const auto& B : Buckets)
				{
					const uint64_t Key = static_cast<uint64_t>(B.first);
					const int64_t BX = static_cast<int64_t>(static_cast<int32_t>(static_cast<uint32_t>(Key >> 32)));
					const int64_t BY = static_cast<int64_t>(static_cast<int32_t>(static_cast<uint32_t>(Key & 0xffffffffull)));
					if (BX < BX0 || BX > BX1 || BY < BY0 || BY > BY1) continue;
					for (size_t I : B.second) Consider(I);
				}
			}
			else
			{
				for (int64_t BX = BX0; BX <= BX1; ++BX)
				{
					for (int64_t BY = BY0; BY <= BY1; ++BY)
					{
						const auto It = Buckets.find(PlacesBucketKey(BX, BY));
						if (It == Buckets.end()) continue;
						for (size_t I : It->second) Consider(I);
					}
				}
			}
			// Nearest first; equal distances keep file order, so results never depend on hash order.
			std::sort(Hits.begin(), Hits.end());
			Out.reserve(Hits.size());
			for (const auto& H : Hits) Out.push_back(&PlaceList[H.second]);
		}

		const Place* Index::Nearest(double XM, double YM, double MaxM, uint32_t KindMask) const
		{
			std::vector<const Place*> Found;
			Query(XM, YM, MaxM, KindMask, Found);
			return Found.empty() ? nullptr : Found.front();
		}

		void Index::PlotsOf(const std::string& SettlementId, std::vector<const Plot*>& Out) const
		{
			Out.clear();
			if (SettlementId.empty()) return;
			for (const Plot& P : PlotList)
				if (P.SettlementId == SettlementId) Out.push_back(&P);
		}

		size_t Index::CountOf(Kind K) const
		{
			size_t N = 0;
			for (const Place& P : PlaceList)
				if (P.K == K) ++N;
			return N;
		}
	}
}
