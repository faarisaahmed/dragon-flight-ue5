#pragma once

// UE-free (see DragonCoreTypes.h). Kolbeinn in the surf (STORY_BIBLE §8 VI beats 3-5: "His rope frays over a sharp ledge and
// parts. He goes into the surf in his mail. The choice, open and timed by the surf: hover and take his weight (grab the
// trailing rope and hold him above the swell: drains wing stamina, raises Weariness); pluck him from the water in his
// forefeet and set him on a ledge (a precision task at speed and low height); leave him (his crew hauls him out
// half-drowned with a boathook)"; ROADMAP M8 "Rescue carry of a person (Kolbeinn in mail, the short-lift band)"; IMPL_M8 §4).
//
//   Hanging   on his rope down the cliff (the game draws it)
//   Falling   the rope parted: a drop under gravity to the sea (a ledge on the way is the game's business)
//   InSurf    in the swell at the cliff foot, drifting; the window (SurfWindowS) runs
//   Held      he hovers over him with the trailing rope in his claws: HoldS of steady hover (within HoldR, AglMin..AglMax,
//             slower than HoldSpeedMax) and the crew get a second line on him and haul him up: Saved (by hover)
//   Carried   plucked: low (under PluckAglMax), close (PluckR) and not too fast (PluckSpeedMax): in his forefeet (the
//             game's grab component carries him, 138 kg: the short-lift band); set down on the ground: Saved (by pluck)
//   Saved     on a ledge, coughing
//   Hauled    left: the window ran out and his crew boathook him out half-drowned (he lives)
// Nobody dies: every branch ends with him alive. Dt in seconds, metres; stable at any Dt (no integrator to blow up).

#include "Core/DragonCoreTypes.h"
#include <cstdint>

namespace DragonCore
{
	namespace Rescue
	{
		enum class Phase : uint8_t { Hanging, Falling, InSurf, Held, Carried, Saved, Hauled, Count };
		const char* PhaseName(Phase P);
		enum class How : uint8_t { None, Hover, Pluck, Left };
		const char* HowName(How H);

		/** Kolbeinn in mail, soaked: inside the 90-155 kg short-lift band of DragonCore::Carry::LimitsFor. */
		constexpr double KolbeinnKg = 138.0;

		struct Params
		{
			double Gravity = 9.81;
			double SurfWindowS = 75.0;
			double HoldS = 7.0;
			double HoldR = 9.0;
			double HoldAglMin = 2.0, HoldAglMax = 14.0;
			double HoldSpeedMax = 7.0;
			double HoldDecayPerS = 0.5;   // hold progress lost per second away
			double PluckR = 4.5;
			double PluckAglMax = 5.0;
			double PluckSpeedMax = 16.0;
			double DriftMS = 0.35;        // the swell carries him toward the cliff foot
		};

		/** The dragon this frame (metres; AglM over the sea under him). */
		struct Dragon
		{
			Vec3 Pos;
			double AglM = 100.0;
			double SpeedMS = 0.0;
			bool bCanGrab = true;         // claws free (not carrying a creel)
		};

		class Swimmer
		{
		public:
			void Hang(const Vec3& At) { Pos = At; P = Phase::Hanging; T = 0.0; Vz = 0.0; HoldT = 0.0; Method = How::None; }
			/** The rope parts at his position; SeaZ the surface (0). */
			void Part(double SeaZ = 0.0) { if (P == Phase::Hanging) { P = Phase::Falling; Vz = 0.0; T = 0.0; Sea = SeaZ; } }
			/** One frame. Toward: where the swell carries him (the cliff foot), Z ignored. Returns true when the phase changed. */
			bool Tick(double Dt, const Dragon& D, const Vec3& Toward, const Params& Pr = Params());
			/** The game: he was set down on the ground while carried. */
			void SetDown() { if (P == Phase::Carried) { P = Phase::Saved; Method = How::Pluck; T = 0.0; } }
			/** The game while carried: where his claws hold him. */
			void CarriedAt(const Vec3& At) { if (P == Phase::Carried) Pos = At; }
			/** Autoplay "leave him": the window closes now. */
			void CloseWindow(const Params& Pr = Params()) { if (P == Phase::InSurf || P == Phase::Held) T = Pr.SurfWindowS; }

			Phase GetPhase() const { return P; }
			How GetHow() const { return Method; }
			const Vec3& GetPos() const { return Pos; }
			double GetT() const { return T; }
			double GetHold01(const Params& Pr = Params()) const { return Pr.HoldS > 0.0 ? HoldT / Pr.HoldS : 1.0; }
			double GetWindowLeftS(const Params& Pr = Params()) const { return (P == Phase::InSurf || P == Phase::Held) ? (Pr.SurfWindowS - T > 0.0 ? Pr.SurfWindowS - T : 0.0) : 0.0; }
			bool IsDone() const { return P == Phase::Saved || P == Phase::Hauled; }

		private:
			Vec3 Pos;
			Phase P = Phase::Hanging;
			How Method = How::None;
			double T = 0.0, Vz = 0.0, HoldT = 0.0, Sea = 0.0;
		};
	}
}
