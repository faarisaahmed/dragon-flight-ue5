#pragma once

// UE-free (see DragonCoreTypes.h). The world's named and useful places, read from the M3 bake
// (ROADMAP M3; SYS_OpenWorld §6.1, §7.3, §8, §10.1; STORY_BIBLE §4, §5.3), so every system asks one
// index "what is here?" instead of re-parsing JSON:
//
//   Data/World/Settlements.json   Tools/WorldBake/settlements.py   (+ vardvik_layout.py for Varðvík)
//   Data/World/Places.json        Tools/WorldBake/places.py
//   Data/World/World.json         "village" plots, each tagged with "settlement" and "role"
//
// The game reads the copies in Content/WorldData (the builder's CopyRuntimeData), falling back to
// Data/World like UDragonWorldSubsystem::DataDir(). UDragonPlacesSubsystem wraps one Index.
//
// File coordinates are World.json's: web metres (x east, z south, h up). In memory everything is UE
// metres: X = x, Y = z, Z = h (the same single axis swap the bake uses; nothing is mirrored).
// Yaw in files is World.json's plot yaw (radians, web convention); in memory UE degrees,
// YawDeg = -deg(yaw) (DragonVillage.cpp's mapping, before its +90 kit offset).
//
// --- Settlements.json (normative) -------------------------------------------------------------------
// {
//   "version": 1,
//   "tool": "settlements.py", "seed": 7,
//   "settlements": [
//     { "id": "place_vardvik",          FDragonIds id (Places.csv); the 12 Regard settlements use
//                                         DragonCore::SettlementIds; camps and works use camp_* / works_*
//       "isle": "isle_vardey",
//       "type": "home_port",            home_port | hamlet | farmstead | shieling | market | gaelic |
//                                         croft | camp | works
//       "x": -40, "z": -2050, "h": 6,  centre (the main square or the camp fire)
//       "r": 780,                        radius that contains every plot (m)
//       "regard": 0,                     index into DragonCore::SettlementIds, -1 for camps and works
//       "plots": [12, 13, 14],           indices into World.json "village"
//       "cairn": "cairn_vardvik",        Places.json id of its cairn, "" when none
//       "boats": [[x, z, yaw], ...],     moorings / beach places for boats (M5 puts færings there)
//       "paths": { "nodes": [[x, z, h, "door"], ...],   tag: door | byre | rack | boat | square | gate | cairn | path
//                  "links": [[0, 3], [3, 7], ...] }      undirected, door -> byre -> rack -> boat
//     }, ...
//   ]
// }
//
// --- Places.json (normative) --------------------------------------------------------------------------
// {
//   "version": 1, "tool": "places.py",
//   "places": [
//     { "id": "view_hrimey", "kind": "viewpoint", "x": 0, "z": 0, "h": 812.4, "isle": "isle_hrimey",
//       "yaw": 0.0, "r": 6.0, "prom": 41.0, "name": "", "flags": [], "fireH": -1 }, ...
//   ]
// }
//   kind      perch | viewpoint | picture_stone | lair_candidate | story_lair | cairn | landmark
//   id        perch_0001..; view_<isle>; stone_01..20; lair_c01..18; story lairs use their stack/isle
//             id + "_lair" (stack_snaelda_lair); cairn_<settlement or isle>; landmark ids are the
//             Places.csv ids they name (stack_kerlingin, place_austrvarda, place_vardfell...)
//   h         the TOP he stands on (perch/viewpoint) or the ground (everything else), metres
//   yaw       facing (lairs: the shelf's open side; stones: the carved face), radians, web convention
//   r         usable radius (perch top, lair shelf half-width, cairn footprint), metres
//   prom      prominence above the 7x7 neighbourhood (perch, viewpoint), else 0
//   name      a Places.csv id that names it on the chart ("" = unnamed: the kind's generic label)
//   fireH     cairns and beacons: the fire's height above h (kit_norse_sockets.json: cairn_b 5.2,
//             austrvarda_a 41.5), -1 when it has no fire. ADragonHearths burns it when lit.
//   (M5: the index also adds a perch "roof_<plot>" on every house ridge of a home port: Varðvík's roofs)
//   flags     subset of "roof" (a settlement roof ridge), "authored" (placed by hand, not found),
//             "wind" (faces away from windBearing), "listen" (perch-and-listen roof, M4), "lit" (a
//             cairn that starts lit), "tithe" (a Tíund site), "gaelic" (Ogham-edged picture stone)

#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include <cstdint>
#include <map>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Places
	{
		enum class Kind : uint8_t
		{
			Perch,
			Viewpoint,
			PictureStone,
			LairCandidate,      // baked (no caves): unlock after Ch VIII (C19)
			StoryLair,          // Mávastakkr, Snælda, Steðji (Ch I's choice)
			Cairn,
			Landmark,
			Count
		};
		const char* KindName(Kind K);             // "perch", "viewpoint", ...
		bool KindFromName(const std::string& Name, Kind& Out);
		inline uint32_t KindBit(Kind K) { return 1u << static_cast<uint32_t>(K); }
		constexpr uint32_t AllKinds = 0xFFFFFFFFu;

		enum class Flag : uint32_t
		{
			Roof = 1u << 0, Authored = 1u << 1, Wind = 1u << 2, Listen = 1u << 3,
			Lit = 1u << 4, Tithe = 1u << 5, Gaelic = 1u << 6
		};
		bool FlagFromName(const std::string& Name, Flag& Out);

		struct Place
		{
			std::string Id;
			Kind K = Kind::Perch;
			Vec3 PosM;                  // UE metres (Z = h)
			std::string IslandId;
			double YawDeg = 0.0;        // UE degrees
			double RadiusM = 0.0;
			double ProminenceM = 0.0;
			std::string NameId;
			uint32_t Flags = 0;
			double FireHeightM = -1.0;  // < 0: no fire
			bool Has(Flag F) const { return (Flags & static_cast<uint32_t>(F)) != 0; }
		};

		/** One building or prop of a settlement (a World.json "village" entry). */
		struct Plot
		{
			int Index = -1;             // in World.json "village"
			std::string SettlementId;   // "" for an untagged (pre-M3) plot
			std::string Role;           // house | hall | byre | boatshed | workshop | rack | wall | cairn | square | hut | mew | sling | post | landmark
			std::string Kind;           // the kit kind (cottage, turf, blackhouse, austrvarda...)
			std::string Mesh;           // an explicit kit mesh ("austrvarda_a"), "" = by kind and index
			std::string LandmarkId;     // "place_austrvarda" for named single buildings, else ""
			Vec3 PosM;                  // UE metres; Z = levelled ground h
			double YawDeg = 0.0;        // UE degrees (before DragonVillage's kit offset)
			double Scale = 1.0;
			bool bStilt = false;
		};

		struct PathNode
		{
			Vec3 PosM;
			std::string Tag;            // door | byre | rack | boat | square | gate | cairn | path
		};

		struct Settlement
		{
			std::string Id;
			std::string IslandId;
			std::string Type;           // see the format above
			Vec3 CentreM;
			double RadiusM = 0.0;
			int RegardIndex = -1;       // DragonCore::SettlementIds index; -1 for camps and works
			std::vector<int> Plots;     // indices into Index::GetPlots()
			std::string CairnId;
			struct Boat { Vec3 PosM; double YawDeg = 0.0; };
			std::vector<Boat> Boats;
			std::vector<PathNode> Nodes;
			std::vector<std::pair<int, int>> Links;
		};

		/** All three files, indexed. Build once, read anywhere (game thread or not: it is immutable after Load). */
		class Index
		{
		public:
			/**
			 * Settlements and Places may be null (a world baked before M3: then only the plots load,
			 * untagged). World must hold "village". False with an error on a malformed file; a single
			 * bad entry is skipped and counted in Warnings().
			 */
			bool Load(const Json* SettlementsJson, const Json* PlacesJson, const Json& WorldJson, std::string* OutError = nullptr);

			const std::vector<Place>& GetPlaces() const { return PlaceList; }
			const std::vector<Plot>& GetPlots() const { return PlotList; }
			const std::vector<Settlement>& GetSettlements() const { return SettlementList; }

			const Place* FindPlace(const std::string& Id) const;
			const Settlement* FindSettlement(const std::string& Id) const;
			/** The settlement whose radius contains (X, Y) nearest its centre, within MaxExtraM beyond its radius. */
			const Settlement* SettlementAt(double XM, double YM, double MaxExtraM = 0.0) const;

			/**
			 * Places within RadiusM of (X, Y) (horizontal), of the kinds in KindMask, nearest first.
			 * A 500 m spatial hash; ~600 perches cost a handful of buckets per query.
			 */
			void Query(double XM, double YM, double RadiusM, uint32_t KindMask, std::vector<const Place*>& Out) const;
			/** The nearest of the kinds within MaxM, or nullptr. */
			const Place* Nearest(double XM, double YM, double MaxM, uint32_t KindMask) const;

			/** Plots of one settlement (pointers into GetPlots()). */
			void PlotsOf(const std::string& SettlementId, std::vector<const Plot*>& Out) const;

			int Warnings() const { return WarningCount; }
			size_t CountOf(Kind K) const;

		private:
			/** M5: a roof perch (flags roof + listen) on every house ridge of a home port ("roof_<plot>"). */
			void AddRoofPerches();
			std::vector<Place> PlaceList;
			std::vector<Plot> PlotList;
			std::vector<Settlement> SettlementList;
			std::map<std::string, size_t> PlaceById;
			std::map<std::string, size_t> SettlementById;
			std::map<int64_t, std::vector<size_t>> Buckets;    // key = (bx << 32) | (by & 0xffffffff)
			int WarningCount = 0;
		};

		constexpr double BucketM = 500.0;
	}
}
