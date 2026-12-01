#pragma once

// UE-free (see DragonCoreTypes.h). The model behind Mór's Chart (ROADMAP M3, C30; SYS_UI §8.2-8.6;
// STORY_BIBLE §5.4): what he has explored and sighted (fog), where he has flown (the trail), the
// player's pins and the one tracked waypoint, the places he has sighted or discovered, the
// hunter-activity heat he has witnessed, and whether Mór's ink has taken over from his charcoal.
//
// Everything here is plain data plus pure functions, so Tests/Core covers it on the dev Mac;
// UDragonAtlasSubsystem (DragonAtlasSubsystem.h) owns one AtlasStateData, drives it from the game
// and uploads the fog to a texture. This header is NORMATIVE: the numbers below are the spec.
//
// Coordinates: METRES on UE axes (X east, Y south; compass north is -Y), the frame of
// ADragonPawn::GetPosM() and of World.json's (x, z) (UE X = web x, UE Y = web z). The world is the
// square [-WorldSizeM/2, +WorldSizeM/2] on both axes. A grid of resolution N covers it with texel
// (i, j) centred on X = -S/2 + (i + 0.5) * S / N, Y = -S/2 + (j + 0.5) * S / N; row j = 0 is the
// north edge, so a grid is laid out exactly like Map_4096.jpg and the chart's sheet (u = i/N, v = j/N).

#include "Core/DragonJson.h"
#include <cstdint>
#include <map>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Atlas
	{
		constexpr double WorldSizeM = 45000.0;      // World.json terrainSize
		constexpr int ExploredRes = 1024;           // 43.9 m per texel
		constexpr int SightedRes = 512;             // 87.9 m per texel
		constexpr int HeatRes = 64;                 // 703 m per cell
		constexpr double StampEveryS = 0.25;        // game seconds between fog stamps (the subsystem's clock)
		constexpr double TrailEveryS = 2.0;         // a trail point every 2 game seconds...
		constexpr int MaxTrail = 600;               // ...for the last 20 minutes
		constexpr double TrailMinStepM = 4.0;       // a hovering dragon does not fill the ring with one point
		constexpr int MaxPins = 64;
		constexpr int MaxPinLabelChars = 24;        // Unicode code points, not bytes
		constexpr double TrackHoldS = 120.0;        // a player's track is not taken back by the story for 2 minutes
		constexpr double HeatHalfLifeHours = 48.0;  // two in-game days
		constexpr double SightedVeilWeight = 0.45;  // veil alpha = 1 - max(Explored, 0.45 * Sighted)
		constexpr double ViewpointRevealM = 8000.0; // a viewpoint lifts the fog this far (SYS_OpenWorld §8)
		constexpr uint8_t ViewpointExplored = 200;  // ...to this Explored value (a sketch, not his own flight)

		// --- radii and visibility (SYS_UI §8.2) ----------------------------------------------------

		/** Explored radius Re = clamp(350 + 1.8 * AGL, 350, 3000) m. AGL below 0 counts as 0. */
		double ExploredRadiusM(double AglM);
		/** Sighted radius Rs = clamp(2500 + 8 * AGL, 2500, 14000) m. */
		double SightedRadiusM(double AglM);
		/**
		 * The multiplier on both radii: (1 - 0.6 Fog01) * (1 - 0.25 Rain01) * (1 - 0.4 Night01), so fog
		 * alone is x0.4, rain x0.75, night x0.6 (SYS_UI's table), and they compound. Inputs clamp to [0, 1].
		 */
		double VisibilityFactor(double Fog01, double Rain01, double Night01);

		/** Explored peaks at 255; Sighted at this (SYS_UI: "values up to 160 of 255"). */
		constexpr uint8_t SightedPeak = 160;
		/** The outer fraction of a stamp's radius over which it falls to 0 (smoothstep). */
		constexpr double StampSoft = 0.30;

		// --- grids ---------------------------------------------------------------------------------

		/** A half-open texel rectangle [X0, X1) x [Y0, Y1). Empty when X0 >= X1 or Y0 >= Y1. */
		struct Rect
		{
			int X0 = 0, Y0 = 0, X1 = 0, Y1 = 0;

			bool IsEmpty() const { return X0 >= X1 || Y0 >= Y1; }
			/** The union (the bounding rectangle); an empty side is ignored. */
			void Add(const Rect& O);
			/** Grown by N texels on every side, then clipped to [0, Res). */
			Rect Expanded(int N, int Res) const;
			/** Scaled from a grid of FromRes to one of ToRes (covering every texel the source touched). */
			Rect Rescaled(int FromRes, int ToRes) const;
			int Width() const { return IsEmpty() ? 0 : X1 - X0; }
			int Height() const { return IsEmpty() ? 0 : Y1 - Y0; }
			bool operator==(const Rect& O) const { return X0 == O.X0 && Y0 == O.Y0 && X1 == O.X1 && Y1 == O.Y1; }
		};

		/** World metres -> continuous grid coordinates (texel centres at .5). */
		double ToGrid(double M, int Res);
		/** Grid coordinate (texel index + 0.5 = centre) -> world metres. */
		double FromGrid(double G, int Res);

		/** A square byte grid over the world. Value 0 = nothing, 255 = fully. */
		class Grid
		{
		public:
			explicit Grid(int InRes = 0) { Reset(InRes); }
			void Reset(int InRes);                     // all zero
			void Fill(uint8_t V);
			int Res() const { return N; }
			uint8_t At(int I, int J) const { return V[static_cast<size_t>(J) * N + I]; }
			void SetAt(int I, int J, uint8_t Value) { V[static_cast<size_t>(J) * N + I] = Value; }
			const std::vector<uint8_t>& Data() const { return V; }
			std::vector<uint8_t>& DataMutable() { return V; }

			/**
			 * Max-blends a disc centred at (XM, YM) metres: Peak inside (1 - Soft) * RadiusM, then
			 * Peak * (1 - smoothstep((d - (1 - Soft) R) / (Soft R))) out to R, rounded to nearest. A texel
			 * is tested at its centre. Never lowers a texel. Returns the rectangle of texels whose value
			 * CHANGED (empty when none did), so a hovering dragon uploads nothing.
			 */
			Rect StampDisc(double XM, double YM, double RadiusM, uint8_t Peak, double Soft = StampSoft);

			/** Bilinear sample at world metres, 0..255 (clamped at the edges). */
			double Sample(double XM, double YM) const;

			/** Texels at or above Threshold; with Mask (same Res), only texels where Mask != 0 count. */
			size_t CountAtLeast(uint8_t Threshold, const std::vector<uint8_t>* Mask = nullptr) const;

			/**
			 * Save codec: each texel quantised to 2^QuantBits levels (round to nearest level L, restored
			 * as L * 255 / (2^QuantBits - 1), so 0 and 255 survive exactly), then run-length encoded as
			 * (LEB128 run length, level byte) pairs, then Base64 (RFC 4648, with padding).
			 * QuantBits is 1..8. A fresh grid packs to a few bytes; a long saga's 1024² Explored to
			 * ~20-60 KB with QuantBits 4.
			 */
			std::string Pack(int QuantBits) const;
			/** Inverse of Pack. False (Out untouched) on bad Base64, a run past the end, or a short grid. */
			static bool Unpack(const std::string& Packed, int Res, int QuantBits, Grid& Out, std::string* OutError = nullptr);

			bool operator==(const Grid& O) const { return N == O.N && V == O.V; }

		private:
			int N = 0;
			std::vector<uint8_t> V;
		};

		/**
		 * The fog veil's alpha for the chart overlay (Explored resolution), inside R expanded by one
		 * texel and clipped (the 3x3 blur reads one texel beyond what changed):
		 *   raw(i, j)  = 255 - max(E(i, j), round(SightedVeilWeight * S(i/2, j/2)))     ink mode
		 *   raw(i, j)  = 255 - E(i, j)                                                     charcoal mode
		 *   Out(i, j)  = round(mean of raw over the 3x3 neighbourhood, edges clamped)
		 * (S is sampled nearest: the Sighted grid is exactly half the Explored resolution.)
		 * Out points at texel (0, 0) of a full ExploredRes-wide alpha image with row Stride bytes; only
		 * the returned rectangle is written. Returns that rectangle (what the caller re-uploads).
		 */
		Rect ComposeVeil(const Grid& Explored, const Grid& Sighted, const Rect& Changed, bool bCharcoal, uint8_t* Out, int Stride);

		/** Fraction 0..1 of LAND texels (LandMask != 0, Explored resolution) with Explored >= 128. 0 when no land. */
		double ChartedFraction(const Grid& Explored, const std::vector<uint8_t>& LandMask);

		// --- places he has seen ----------------------------------------------------------------------

		enum class Seen : uint8_t
		{
			None,           // not on the chart (an island he has not sighted: blank vellum, no label)
			Sighted,        // seen from afar: "Unknown isle" in InkFaded italic (SYS_UI §8.2)
			Discovered      // arrived (or Mór named it): the display name; never goes back
		};

		struct PlaceSeen
		{
			Seen State = Seen::None;
			int64_t Day = -1;           // saga day it was discovered (-1: not discovered, or free flight)
			bool operator==(const PlaceSeen& O) const { return State == O.State && Day == O.Day; }
		};

		/** Ids are FDragonIds ids (isle_*, place_*, stack_*) and Places.json ids (view_*, stone_*, cairn_*...). */
		class DiscoverySet
		{
		public:
			/** None -> Sighted. Returns true when the state changed. */
			bool Sight(const std::string& Id);
			/** Any -> Discovered (Day recorded the first time). Returns true when newly discovered. */
			bool Discover(const std::string& Id, int64_t Day);
			Seen StateOf(const std::string& Id) const;
			bool IsDiscovered(const std::string& Id) const { return StateOf(Id) == Seen::Discovered; }
			size_t Count(Seen AtLeast) const;
			const std::map<std::string, PlaceSeen>& All() const { return Map; }
			void Clear() { Map.clear(); }
			bool operator==(const DiscoverySet& O) const { return Map == O.Map; }

		private:
			std::map<std::string, PlaceSeen> Map;
		};

		// --- the trail ----------------------------------------------------------------------------------

		struct TrailPoint
		{
			float X = 0.f, Y = 0.f;     // metres (float: 45 km at ~4 mm)
			double T = 0.0;             // playtime seconds when it was laid
			bool operator==(const TrailPoint& O) const { return X == O.X && Y == O.Y && T == O.T; }
		};

		/** The breadcrumb ring: the last MaxTrail points, at least TrailEveryS apart and TrailMinStepM apart. */
		class Trail
		{
		public:
			/** Adds when T - last.T >= TrailEveryS and the point moved >= TrailMinStepM (the first always). True when added. */
			bool Offer(double XM, double YM, double T);
			/** Oldest first. */
			std::vector<TrailPoint> Points() const;
			size_t Size() const { return Ring.size(); }
			/** 1 for a point laid now, falling linearly to 0.15 at MaxTrail * TrailEveryS seconds old. */
			static double AlphaForAge(double AgeS);
			void Clear() { Ring.clear(); Head = 0; }
			/** Replaces the ring (oldest first), keeping the newest MaxTrail. */
			void Assign(const std::vector<TrailPoint>& OldestFirst);
			bool operator==(const Trail& O) const { return Points() == O.Points(); }

		private:
			std::vector<TrailPoint> Ring;
			size_t Head = 0;        // index of the oldest once the ring is full
		};

		// --- pins and the tracked waypoint (SYS_UI §8.6) --------------------------------------------

		enum class PinShape : uint8_t { Stone, Eye, Knot, Flame, Tree, Wave, Question, Cross, Count };
		enum class PinInk : uint8_t { Ink, Woad, Madder, Ochre, Count };
		const char* PinShapeName(PinShape S);    // "stone", "eye", "knot", "flame", "tree", "wave", "question", "cross"
		const char* PinInkName(PinInk I);        // "ink", "woad", "madder", "ochre"
		bool PinShapeFromName(const std::string& Name, PinShape& Out);
		bool PinInkFromName(const std::string& Name, PinInk& Out);

		/** The UTF-8 label clamped to MaxChars code points (never splitting a sequence); control chars dropped. */
		std::string ClampLabel(const std::string& Utf8, int MaxChars = MaxPinLabelChars);

		struct Pin
		{
			int Id = 0;                 // > 0, unique within a saga, never reused
			double X = 0.0, Y = 0.0;    // metres
			PinShape Shape = PinShape::Stone;
			PinInk Ink = PinInk::Ink;
			std::string Label;          // UTF-8, ClampLabel'd
			bool operator==(const Pin& O) const { return Id == O.Id && X == O.X && Y == O.Y && Shape == O.Shape && Ink == O.Ink && Label == O.Label; }
		};

		class PinBook
		{
		public:
			/** The new pin's id, or 0 when MaxPins are already placed. */
			int Add(double XM, double YM, PinShape Shape, PinInk Ink, const std::string& Label);
			bool Remove(int Id);
			bool SetLabel(int Id, const std::string& Label);
			const Pin* Find(int Id) const;
			/** The nearest pin within MaxM metres (nullptr when none). */
			const Pin* Nearest(double XM, double YM, double MaxM) const;
			const std::vector<Pin>& All() const { return Pins; }
			int GetNextId() const { return NextId; }
			void Clear() { Pins.clear(); NextId = 1; }
			/** Load path: takes pins as saved (ids kept; NextId = max(NextId, max id + 1)); drops extras past MaxPins. */
			void Assign(const std::vector<Pin>& In, int InNextId);
			bool operator==(const PinBook& O) const { return Pins == O.Pins && NextId == O.NextId; }

		private:
			std::vector<Pin> Pins;
			int NextId = 1;
		};

		enum class TrackKind : uint8_t { None, Pin, Place, Story };
		const char* TrackKindName(TrackKind K);  // "none", "pin", "place", "story"
		bool TrackKindFromName(const std::string& Name, TrackKind& Out);

		/** The one tracked waypoint: an Ember marker in the world and on the compass. */
		struct Track
		{
			TrackKind Kind = TrackKind::None;
			std::string Id;             // the pin id as text, a place id, or a story marker id
			double X = 0.0, Y = 0.0;    // metres (copied, so a pin removed later still clears cleanly)
			double SetAtS = -1.0;       // playtime seconds when the PLAYER set it (-1: the story set it)
			bool operator==(const Track& O) const { return Kind == O.Kind && Id == O.Id && X == O.X && Y == O.Y && SetAtS == O.SetAtS; }
		};

		/**
		 * Whether a new story objective may take the track over: when nothing is tracked, the story
		 * already has it, or the player set theirs at least TrackHoldS ago (SYS_UI §8.6).
		 */
		bool StoryMayRetake(const Track& Current, double NowPlaytimeS);

		// --- hunter-activity heat (SYS_UI §8.3) ---------------------------------------------------------

		/** Amounts for what he witnessed (the subsystem's sources). */
		namespace HeatAmount
		{
			constexpr double HunterSeenPerMinute = 0.15;   // per hood-man in view, per minute
			constexpr double Alert = 0.6;                  // a camp roused against him (stage >= Pin)
			constexpr double SignFound = 0.4;              // a trap, snare or net rack found
			constexpr double HornHeard = 0.2;              // at the estimated bearing and distance
			constexpr double CampScouted = 1.0;            // held (no decay) while the camp is active
		}

		class HeatGrid
		{
		public:
			HeatGrid() { Clear(); }
			void Clear();
			/** Adds Amount at (XM, YM), split bilinearly over the four nearest cell centres. Cells cap at 3. */
			void Add(double XM, double YM, double Amount);
			/** A held source (a scouted camp): Level is applied as a floor at that point until Release. */
			void Hold(const std::string& Id, double XM, double YM, double Level = HeatAmount::CampScouted);
			void Release(const std::string& Id);
			/** Every cell *= 0.5^(GameHours / HeatHalfLifeHours); held sources do not decay. */
			void Decay(double GameHours);
			/** Bilinear heat at a point, max'd with every held source within one cell (linear falloff to 0 at 1.5 cells). */
			double At(double XM, double YM) const;
			/** 0 none (< 0.15), 1 single hatch (< 0.5), 2 cross-hatch (< 1.0), 3 dense (>= 1.0). */
			static int LevelOf(double Heat);
			double Cell(int I, int J) const { return Cells[static_cast<size_t>(J) * HeatRes + I]; }
			const std::vector<float>& CellsData() const { return Cells; }
			struct Held { double X = 0.0, Y = 0.0, Level = 1.0; bool operator==(const Held& O) const { return X == O.X && Y == O.Y && Level == O.Level; } };
			const std::map<std::string, Held>& HeldSources() const { return HeldMap; }
			/** Load path. Cells must hold HeatRes * HeatRes values (else ignored). */
			void Assign(const std::vector<float>& InCells, const std::map<std::string, Held>& InHeld);
			/** Cells are compared after the save codec's quantisation (1/64 steps), so a round trip is equal. */
			bool operator==(const HeatGrid& O) const;

		private:
			std::vector<float> Cells;
			std::map<std::string, Held> HeldMap;
		};

		// --- the blob -------------------------------------------------------------------------------------

		/**
		 * The "Atlas" save blob (ROADMAP C28), version 1. M1A wrote it as {} with no owner; M3 fills it
		 * WITHOUT a version bump: every member is optional and a missing one keeps its default, so {}
		 * still reads as "a blank chart in charcoal".
		 *
		 * {
		 *   "explored": { "res": 1024, "q": 4, "rle": "<Grid::Pack>" },
		 *   "sighted":  { "res": 512,  "q": 4, "rle": "..." },
		 *   "places":   { "isle_vardey": [2, 0], "isle_hagey": [1, -1] },      [Seen as int, day]
		 *   "trail":    [[x, y, t], ...]                                         oldest first, x/y rounded to 0.1 m
		 *   "pins":     { "next": 4, "list": [{ "id": 1, "x": 0, "y": 0, "shape": "stone", "ink": "woad", "label": "nest?" }] },
		 *   "track":    { "kind": "pin", "id": "1", "x": 0, "y": 0, "at": 812.5 },
		 *   "heat":     { "q": "<Base64 of HeatRes² bytes, round(min(cell, 3.98) * 64)>", "held": { "camp_lundr": [x, y, 1.0] } },
		 *   "inked": true, "inkedDay": 3, "inkReveal": false
		 * }
		 * A grid whose res differs from this build's is dropped (logged by the caller), never rescaled.
		 */
		struct AtlasStateData
		{
			Grid Explored = Grid(ExploredRes);
			Grid Sighted = Grid(SightedRes);
			DiscoverySet Places;
			Trail Breadcrumbs;
			PinBook Pins;
			Track Tracked;
			HeatGrid Heat;
			bool bInked = false;            // Mór's ink has taken over (the flag chart_inked was seen)
			int64_t InkedDay = -1;
			bool bInkRevealPending = false; // play the ink-spreads-along-his-tracks reveal at the next chart open

			Json ToJson() const;
			/** Missing members keep defaults; a member of the wrong type is an error. {} is valid. */
			static bool FromJson(const Json& J, AtlasStateData& Out, std::string* OutError = nullptr);
			bool operator==(const AtlasStateData& O) const;
			bool operator!=(const AtlasStateData& O) const { return !(*this == O); }
		};

		/**
		 * One fog step at the dragon (both grids, max-blended). Returns the Explored-resolution rectangle
		 * that changed in EITHER grid (Sighted's rectangle rescaled), for ComposeVeil and the upload.
		 */
		Rect StampView(AtlasStateData& S, double XM, double YM, double AglM, double Visibility);

		/** A viewpoint: Sighted 255 and Explored ViewpointExplored within ViewpointRevealM (soft edge). */
		Rect RevealViewpoint(AtlasStateData& S, double XM, double YM);

		/** Debug and the ui_chart_* shots: everything explored (255) or nothing. Returns the whole grid. */
		Rect RevealAll(AtlasStateData& S);
	}
}
