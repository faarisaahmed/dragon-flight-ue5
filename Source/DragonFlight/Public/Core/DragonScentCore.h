#pragma once

// UE-free (see DragonCoreTypes.h). His scent and spoor, and the elkhounds that run it (ROADMAP M6;
// SYS_Hunters §3.5; STORY_BIBLE §6.4 "Elkhounds: follow a scent trail that decays; water, surf, streams,
// steam and rain break it"; IMPL_M6 §3).
//
//   Trail      a ring of 2,048 points he lays on his feet every 4 m (pads where he lands and leaves the
//              ground). Scent: strength 1, half-life 1.5 game hours, x3 decay in rain, x0.4 when he is wet,
//              x0.25 on bare rock. Water lays NOTHING and breaks the run (a burn waded, a lake dived), as
//              does flight (a gap of more than 60 m). Tracks (what a tracker or the player's sense mode sees)
//              last by ground: snow 6 h, moor 3 h, sand 2 h, grass and bracken 1 h, rock and water never.
//   Hound      one mind per dog. Heel by the handler; Cast for a line (downwind of a point it smells him
//              400 m off, upwind only within 60 m); Track the run point by point, galloping when it is hot;
//              Bay when he is on the ground within 40 m (hold 9-16 m off and give tongue: a noise the
//              hunters hear 300 m off; never a bite); Lost where the run breaks (casts 25 s round the last
//              point, sniffing the ground within 60 m only); Recall to the handler; Flee 30 s from a huff.
//
// Units: metres, UE axes; T in game HOURS (the trail's clock), Dt in seconds. Every step is an exact,
// bounded move (min(distance, speed * dt)), sub-stepped at 0.25 s, so a 3 fps frame is the same walk.

#include "Core/DragonCoreTypes.h"
#include <cstdint>
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Scent
		{
			enum class Ground : uint8_t { Grass, Moor, Sand, Snow, Rock, Bracken, Water, Count };
			enum class PointKind : uint8_t { Track, Pad };

			constexpr double HalfLifeH = 1.5;
			constexpr double LayStepM = 4.0;
			constexpr double BreakGapM = 60.0;
			constexpr int TrailSize = 2048;

			/** How long his tracks stay readable on a ground (game hours; 0 = none). Rain divides by 3. */
			double TrackLifeH(Ground G);
			/** How much scent a ground holds (rock 0.25, water 0). */
			double GroundScentMul(Ground G);

			struct Point
			{
				Vec3 Pos;
				double T = 0.0;             // game hours when laid
				float Strength = 1.f;
				Ground G = Ground::Grass;
				PointKind Kind = PointKind::Track;
				uint32_t Seq = 0;           // 1, 2, 3 ... in laying order (0 = empty)
				bool bBreakBefore = false;  // the run broke between the previous point and this one (water, flight)
			};

			class Trail
			{
			public:
				Trail() { Ring.resize(TrailSize); }
				void Clear();
				/** A point where he stands (the game spaces them LayStepM apart). Water lays nothing and breaks the run. */
				void Lay(const Vec3& PosM, double T, Ground G, bool bWet, PointKind Kind = PointKind::Track);
				/** He left the ground or the land: the next point starts a new run. */
				void Break() { bBroken = true; }
				int Num() const { return Count; }
				/** 0 = oldest .. Num()-1 = newest. */
				const Point& At(int I) const { return Ring[static_cast<size_t>((Head - Count + I + 2 * TrailSize) % TrailSize)]; }
				const Point* Newest() const { return Count ? &At(Count - 1) : nullptr; }
				/** The point with this sequence number, or -1 when the ring has overwritten it. */
				int IndexOfSeq(uint32_t Seq) const;
				/** Scent left at Now (0..1). Rain01 1 = steady rain (x3 decay). */
				static double ScentOf(const Point& P, double Now, double Rain01);
				/** Tracks still readable at Now. */
				static bool TrackVisible(const Point& P, double Now, double Rain01);
				uint32_t LastSeq() const { return NextSeq - 1; }

			private:
				std::vector<Point> Ring;
				int Head = 0;               // next write slot
				int Count = 0;
				uint32_t NextSeq = 1;
				bool bBroken = true;        // the first point of a game starts a run
				bool bHaveLast = false;
				Vec3 LastPos;
			};

			/** Can a hound at HoundM smell a point at PtM? Within UpwindR always; within DownwindR when the wind carries from it to the hound. */
			bool InScentCone(const Vec3& HoundM, const Vec3& PtM, const Vec3& WindTo, double WindSpeed, double UpwindR, double DownwindR);

			struct HoundParams
			{
				double DownwindR = 400.0;
				double UpwindR = 60.0;
				double MinScent = 0.05;
				double CastSpeed = 4.5;      // m/s, nose down, ranging
				double TrackSpeed = 7.5;     // a trot on a cold line
				double GallopSpeed = 11.5;   // a hot line (< 10 game minutes old) or the bay
				double HeelSpeed = 3.6;
				double BayR = 40.0;          // he is on the ground this close: bay
				double HoldMinR = 9.0, HoldMaxR = 16.0;   // the bay holds here, never closer
				double ReachM = 3.5;         // a point is "reached"
				double LostCastS = 25.0;
				double LostSniffR = 60.0;    // casting after a break sniffs the ground only this far
				double FleeS = 30.0;
				double ScentMul = 1.0;       // difficulty: a fainter line still owned (MinScent / ScentMul)
				double SpeedMul = 1.0;       // difficulty
				double HotH = 10.0 / 60.0;
			};

			enum class Mode : uint8_t { Heel, Cast, Track, Bay, Lost, Recall, Flee, Count };
			const char* ModeName(Mode M);

			struct Mind
			{
				Mode M = Mode::Heel;
				Vec3 Pos;
				Vec3 Vel;
				double YawRad = 0.0;
				double ModeT = 0.0;          // seconds in this mode
				uint32_t OnSeq = 0;          // the trail point it is running to
				uint32_t LastSeq = 0;        // the last point it reached (Lost casts round it)
				int Index = 0;               // 0 Hríð (leads), 1 Él, 2 Þoka: the fan-out and the voice
				double FleeT = 0.0;
				int Breaks = 0;              // runs lost this hunt
				double ScentNow = 0.0;       // what it is following (0..1): the HUD, the voice
			};

			struct Senses
			{
				Vec3 Dragon;
				bool bDragonOnFeet = false;  // on the ground, not swimming
				Vec3 WindTo = Vec3(1.0, 0.0, 0.0);   // unit, where the wind blows TO
				double WindSpeed = 5.0;
				double Now = 0.0;            // game hours (the trail's clock)
				double Rain01 = 0.0;
				Vec3 Handler;
				bool bCast = false;          // the handler sends it (Cast from Heel)
				bool bRecall = false;        // the handler whistles it in
				bool bFear = false;          // a huff or a roar within 60 m this frame
			};

			struct StepOut
			{
				bool bBaying = false;        // giving tongue this step
				bool bStartedBay = false;    // the bay began this step
				bool bLostRun = false;       // the run broke under its nose this step
				bool bGaveUp = false;        // a Lost cast ran out this step
				bool bSniffing = false;      // nose down (Cast, Track on a cold line, Lost)
				double Speed = 0.0;
			};

			/** One dog, one step (sub-steps of 0.25 s inside). */
			void Step(Mind& H, const Trail& T, const Senses& S, const HoundParams& P, double Dt, StepOut& Out);

			/** The freshest point it can smell from where it stands (Cast), -1 when none. */
			int Acquire(const Mind& H, const Trail& T, const Senses& S, const HoundParams& P, bool bGroundOnly);

			/** Sense mode: the runs of the trail as ribbons (index into the trail, scent 0..1), newest last. */
			struct RibbonPoint { Vec3 Pos; float Alpha = 0.f; bool bStart = false; };
			void Ribbon(const Trail& T, double Now, double Rain01, double MaxDistM, const Vec3& From, std::vector<RibbonPoint>& Out);
		}
	}
}
