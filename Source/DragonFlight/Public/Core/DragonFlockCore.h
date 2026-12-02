#pragma once

// UE-free (see DragonCoreTypes.h). The visible wildlife of M4b (ROADMAP M4 "flock HISM", "gannet rafts as the
// signal", "seabird colonies with a startle wave"; SYS_OpenWorld §5.2-§5.4; STORY_BIBLE Ch I "follow the birds",
// "the herring"): the motion of gannets, kittiwakes and herring, as plain agents ADragonFlocks draws with
// instanced meshes. Docs/Design/IMPL_M4.md §11.1; Tests/Core/test_animal.cpp ("flock").
//
//   Colony   kittiwakes on the ledges of a sea cliff. A few always wheel offshore and swap with sitters. When the
//            colony's watcher (DragonApproachCore) bolts, a STARTLE WAVE runs out from the nest nearest him at
//            WaveMS (40 m/s): each bird lifts off as the front reaches its ledge, drops off the face, wheels out over
//            the sea, and after the species' SettleS (and once he has gone) comes back to its own ledge.
//   Raft     gannets over a herring shoal (the forage field's centre and radius, fed every tick): wheeling 12-35 m
//            up, each bird tipping into a near-vertical plunge on its own timer, under for ~1 s, sitting on the
//            water (the raft), then running off the water back into the wheel. A loud approach scatters them.
//   School   herring at the surface in a few bait balls that drift inside the shoal's disc; fish flash as they
//            turn, some break the surface. A plunge among them splits the ball for a few seconds.
//
// Integration: every agent relaxes its velocity toward a desired one with an exponential (never overshoots), is
// speed-clamped and sub-stepped at <= 0.05 s (at most 8 sub-steps; a longer frame is clamped to 0.4 s), so the
// offscreen game's ~3 fps cannot blow it up (test "stability"). No O(N^2) boid pass: each bird owns an orbit slot
// (radius, height, phase, speed) and aligns to the group's mean heading, which reads as a flock and costs O(N).

#include "Core/DragonCoreTypes.h"
#include "Core/DragonApproachCore.h"
#include "Core/DragonJson.h"
#include "Core/DragonLiftCore.h"
#include <cstdint>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Flock
	{
		/** One species' tuning (Data/Wildlife/Species.json; every member optional, defaults below). */
		struct Species
		{
			std::string Id;              // "gannet", "kittiwake", "herring"
			bool bFish = false;          // "kind": "fish" | "bird"
			double LengthM = 0.9;        // bill to tail (the mesh's scale reads it)
			double SpanM = 1.8;
			double CruiseMS = 14.0;
			double MaxMS = 26.0;
			double FlapHz = 3.0;
			double FlapDeg = 32.0;       // wing stroke amplitude
			double GlideShare = 0.5;     // share of the wheel spent gliding (wings set)
			double TurnPerS = 1.6;       // velocity relaxation rate
			Approach::Observer Watch;    // "alertM", "fleeM", "settleS"
			double WaveMS = 40.0;        // the colony's startle front
			int Count = 40;              // per group
			double WheelRadiusM = 60.0;  // the wheel's radius (rafts: x the shoal's)
			double WheelLowM = 12.0, WheelHighM = 35.0;
			double DiveEveryS = 14.0;    // gannets: mean seconds between one bird's dives
			double SitS = 8.0;           // gannets: mean seconds on the water after a dive
		};

		/** Species.json: {"version":1,"species":[{...}]}. False on a malformed file (Out keeps what parsed). */
		bool LoadSpecies(const Json& J, std::vector<Species>& Out, std::string* OutError = nullptr);
		const Species* FindSpecies(const std::vector<Species>& All, const std::string& Id);

		enum class Act : uint8_t
		{
			Roost,     // on its ledge, wings folded
			Launch,    // off the ledge: a drop and the first beats
			Wheel,     // circling (the colony offshore, the raft over the shoal)
			Return,    // back to its ledge
			Dive,      // a gannet's plunge
			Under,     // below the surface after a plunge (hidden)
			Sit,       // on the water
			TakeOff,   // running off the water
			Scatter,   // bolted from the dragon
			Swim       // a fish
		};
		const char* ActName(Act A);

		struct Agent
		{
			Vec3 P, V;                   // metres, m/s (UE axes)
			double FacingDeg = 0.0;      // yaw while still (roosting: out from the face)
			double Flap = 0.0;           // wing phase (rad)
			double FlapAmp = 0.0;        // current stroke 0..1 (eases)
			double Fold = 0.0;           // 0 wings open .. 1 folded
			double Bank = 0.0;           // roll (rad) from turning
			double T = 0.0;              // seconds in this act
			double Wait = 0.0;           // a timer (next dive, the wave's delay, time on the water)
			double OrbitR = 0.0, OrbitZ = 0.0, OrbitPhase = 0.0, OrbitDir = 1.0, OrbitSpeed = 1.0;
			int Home = -1;               // roost index (colonies)
			Act A = Act::Roost;
			uint32_t Seed = 1;
		};

		/** What the renderer needs (UE degrees: yaw 0 = +X, pitch + nose up, roll + right wing down). */
		struct Pose
		{
			Vec3 P;
			double YawDeg = 0.0, PitchDeg = 0.0, RollDeg = 0.0;
			double WingDeg = 0.0;        // each wing's lift above the body plane (the stroke)
			double SweepDeg = 0.0;       // wings swept back toward the tail (folded ~80)
			bool bVisible = true;
		};
		Pose PoseOf(const Agent& A, const Species& S);

		/** A nest on a cliff ledge: where a bird sits and which way it faces (out over the sea). */
		struct Nest
		{
			Vec3 P;
			double FacingDeg = 0.0;
		};

		/** A sea cliff found on the heightmap (FindSeaCliffs). */
		struct CliffSite
		{
			Vec3 TopM;                   // the lip
			Vec3 FootM;                  // where the face meets the sea
			double FaceYawDeg = 0.0;     // UE yaw the face looks toward (out to sea)
			double DropM = 0.0;
			double Score = 0.0;
		};

		/**
		 * Steep sea-facing faces on an island: points 0.4 R .. 1.4 R from (Cx, Cy) whose ground (25 .. 300 m) drops to the
		 * sea within 140 m along the outward line, at least MinDropM, steeper than 1:1 on average. The best MaxSites,
		 * at least MinSpacingM apart, best first. Deterministic for a heightmap.
		 */
		int FindSeaCliffs(const Lift::HeightQuery& H, double Cx, double Cy, double R, int MaxSites, double MinSpacingM, double MinDropM,
			std::vector<CliffSite>& Out);

		/** Count ledges spread +-HalfWidthM along the face, 15 .. 85 % of the way up it, 0.5 m out from the rock. */
		void NestsOnFace(const Lift::HeightQuery& H, const CliffSite& Site, int Count, double HalfWidthM, uint32_t Seed, std::vector<Nest>& Out);

		/** Shared by the three groups: a deterministic LCG in [0, 1). */
		double Rand01(uint32_t& Seed);

		/** Kittiwakes on a sea cliff (see the header comment). */
		class Colony
		{
		public:
			void Build(const Species& S, const std::vector<Nest>& Nests, const CliffSite& Site, uint32_t Seed);
			/** One frame; Him is the dragon's stimulus measured from the NEAREST nest (DistM) and his position. */
			void Tick(double Dt, const Approach::Stimulus& Him, const Vec3& HimM);
			/** The wave, started at From now (tests and shots; the watcher calls it when it bolts). */
			void Startle(const Vec3& From);

			const std::vector<Agent>& Agents() const { return Birds; }
			const Species& GetSpecies() const { return Sp; }
			const CliffSite& GetSite() const { return Site; }
			const std::vector<Nest>& GetNests() const { return Nests; }
			int CountIn(Act A) const;
			/** The nest nearest P (the watcher's distance), -1 when there are none. */
			int NearestNest(const Vec3& P, double* OutDistM = nullptr) const;
			bool IsStartled() const { return bStartled; }
			double GetStartleT() const { return StartleT; }
			Vec3 GetStartleFrom() const { return StartleFrom; }
			int GetStartleCount() const { return StartleCount; }
			const Approach::Watcher& GetWatcher() const { return Watch; }

		private:
			void Step(Agent& B, double H);
			Species Sp;
			CliffSite Site;
			std::vector<Nest> Nests;
			std::vector<Agent> Birds;
			Vec3 SeaCentre;              // the wheel's centre, offshore
			Approach::Watcher Watch;
			bool bStartled = false;
			double StartleT = 0.0;       // seconds since the wave started
			Vec3 StartleFrom;
			int StartleCount = 0;
			double SwapT = 0.0;
			uint32_t Seed = 1;
		};

		/** Gannets over a shoal (see the header comment). */
		class Raft
		{
		public:
			void Build(const Species& S, int Count, const Vec3& CentreM, double ShoalRadiusM, uint32_t Seed);
			/** CentreM: the shoal now (Z = the sea there). Him: measured from the shoal's centre. */
			void Tick(double Dt, const Vec3& CentreM, const Approach::Stimulus& Him, const Vec3& HimM);
			const std::vector<Agent>& Agents() const { return Birds; }
			const Species& GetSpecies() const { return Sp; }
			int CountIn(Act A) const;
			/** Where birds hit the water since the last call (the UE side throws spray there); cleared by the caller. */
			std::vector<Vec3>& Splashes() { return SplashList; }
			int GetDives() const { return Dives; }
			bool IsScattered() const { return Watch.Get() == Approach::Level::Flee; }

		private:
			void Step(Agent& B, double H);
			Species Sp;
			std::vector<Agent> Birds;
			Vec3 Centre;
			double ShoalR = 70.0;
			Vec3 Threat;
			Approach::Watcher Watch;
			std::vector<Vec3> SplashList;
			int Dives = 0;
			uint32_t Seed = 1;
		};

		/** Herring at the surface (see the header comment). */
		class School
		{
		public:
			void Build(const Species& S, int Count, const Vec3& CentreM, double ShoalRadiusM, uint32_t Seed);
			void Tick(double Dt, const Vec3& CentreM);
			/** A plunge (or anything big) in the water at P: the nearest ball splits for a few seconds. */
			void Scare(const Vec3& P);
			const std::vector<Agent>& Agents() const { return Fish; }
			const Species& GetSpecies() const { return Sp; }
			/** The bait balls' centres now (relative positions resolved). */
			Vec3 BallCentre(int I) const;
			int NumBalls() const { return static_cast<int>(Balls.size()); }

		private:
			struct Ball { double Ang = 0.0, Dist = 0.0, Rad = 12.0, Drift = 0.02, Split = 0.0; };
			Species Sp;
			std::vector<Agent> Fish;
			std::vector<Ball> Balls;
			Vec3 Centre;
			double ShoalR = 70.0;
			double Clock = 0.0;
			uint32_t Seed = 1;
		};
	}
}
