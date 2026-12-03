#pragma once

// UE-free (see DragonCoreTypes.h). The Tíund's set gear (STORY_BIBLE §6.4; SYS_Hunters §2 "Static traps";
// ROADMAP M6; IMPL_M6 §15): the hardware the doctrines call for and Chapter V sets.
//
//   DropNet      a tarred net hung from spars over a logged boil-site: a square SizeM wide at HangM over the sea.
//                He catches it plunging for fish inside it, or flying through its sheet low: it drops over him
//                (a throw-net's bind at sea, both wings). Tell: the glint of the wet net at dawn and dusk
//                (GlintAt: the sun low). Counter: see it, fish elsewhere, knife-edge between spars, burn a spar line.
//   Curtain      (Curtains doctrine) a net hung across a gap from A to B, Z0..Z1 above the sea: flown through
//                below 140 m/s it binds both wings (20 + 0.35 v); above it tears harmlessly (loud). Over it, under
//                it at sea level, or burn an anchor rope.
//   Frame        a fleyg-net frame (torsion swivel frame) in the dunes: it sees him within RangeM with a clear
//                line, winds its crank-ratchet for WindS (the telegraph you hear), then throws a fleyg-net at
//                60 m/s at where he will be; reloads in ReloadS. Bracketing: frames fire in offset pairs (one at
//                his lead, the partner LeadOffsetM to the side he would roll to). Counter: break the line of
//                sight (the wind-up stops) or spark the frame (the skein jams).
//   Ring         the lure-ring: a net staked under the surface round a tethered lure (a seal pup on the strand
//                crying); he lands or plunges inside RadiusM: the ring's frames are cued at once. Tell: a too-round
//                line of floats from the air, boats idling in a crescent with no nets out.
//   Hide / Decoy (Hides and Straw) wet ox-hides on frames (a spark on a hide fizzles; they dry in DryH game
//                hours of sun or wind) and straw-and-sailcloth dragons on poles that draw sparks (they do not breathe).
// Units: metres, seconds, UE axes.

#include "Core/DragonCoreTypes.h"
#include <cstdint>
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Trap
		{
			// --- drop-nets and curtains: a segment test of his flight against a rectangle ------------------------

			struct DropNet
			{
				Vec3 Centre;                   // over the sea (Z = the sea)
				double SizeM = 22.0;           // the square's side
				double HangM = 7.0;            // the net hangs this far above the sea
				double YawRad = 0.0;
				bool bDropped = false;         // fallen (on him or into the sea): re-hung next day
				bool bBurnt = false;           // a spar line burnt: it hangs slack in the sea, harmless
			};

			struct Curtain
			{
				Vec3 A, B;                     // the anchors (Z = the sea or the ground)
				double Z0 = 2.0, Z1 = 40.0;    // the net's bottom and top above the anchors' mean height
				bool bTorn = false;
				bool bBurnt = false;
			};

			constexpr double CurtainTearMS = 140.0;
			/** Bind of a curtain hit at speed V (SYS_Hunters §2 "mist net": 20 + 0.35 v; nothing above 140 m/s: it tears). */
			double CurtainBind(double SpeedMS);

			/** Did his move From -> To pass down into the drop-net's square (a plunge, or low through it)? */
			bool CrossesDropNet(const DropNet& N, const Vec3& From, const Vec3& To);
			/** Did his move From -> To pass through the curtain's sheet? OutAt where. */
			bool CrossesCurtain(const Curtain& C, const Vec3& From, const Vec3& To, Vec3* OutAt = nullptr);
			/** How much a wet net glints toward an eye at Eye with the sun at SunElevDeg (0..1: 1 at dawn/dusk side-lit). */
			double GlintAt(const Vec3& NetAt, const Vec3& Eye, double SunElevDeg, double SunYawRad);

			// --- fleyg-net frames -------------------------------------------------------------------------------

			enum class FrameState : uint8_t { Idle, Winding, Loosed, Reloading, Jammed, Count };
			const char* FrameStateName(FrameState S);

			struct FrameParams
			{
				double RangeM = 220.0;
				double MinRangeM = 18.0;
				double WindS = 3.2;            // the crank-ratchet's telegraph
				double ReloadS = 14.0;
				double NetSpeed = 60.0;        // STORY_BIBLE §6.4: "about 60 m/s"
				double JamS = 45.0;            // a spark on the frame jams its skein this long
				double LeadOffsetM = 12.0;     // Bracketing: the partner's offset to the side he would roll to
				double LoseLosS = 0.6;         // line of sight broken this long: the wind-up is let down
			};

			struct Frame
			{
				Vec3 Pos;                      // the throwing arm's pivot
				double YawRad = 0.0;           // where it faces (it swivels)
				FrameState S = FrameState::Idle;
				double T = 0.0;
				double NoLosT = 0.0;
				int Partner = -1;              // Bracketing pair
				bool bCued = false;            // the ring cued it (it winds even before it sees him)
				bool bArmed = true;            // the story can hold frames
			};

			struct FrameSenses
			{
				Vec3 Dragon;
				Vec3 DragonVel;
				bool bLos = true;              // a clear line from the frame to him (the game's heightfield)
				bool bBracketing = false;      // the doctrine has arrived
				bool bCaptureLive = true;      // a net may bind (Ch V on); otherwise frames still throw (a chase)
			};

			struct Shot
			{
				Vec3 From;
				Vec3 Vel;
				Vec3 Target;                   // the point aimed at before the lead (him, or the partner's offset point)
				double Tti = 1.0;
				bool bPartner = false;         // the bracketing partner's shot (the game looses it from the partner frame)
			};

			/** One frame, one step: appends the nets loosed this step. */
			void StepFrame(Frame& F, const FrameSenses& S, const FrameParams& P, double Dt, std::vector<Shot>& Out);
			/** A spark burst at P within 5 m of the frame jams it. */
			bool SparkFrame(Frame& F, const Vec3& P, const FrameParams& Prm);
			/**
			 * The lead: where to aim a net at Speed from From so it meets a target at To moving at Vel (straight-line
			 * intercept, no gravity: a 60 m/s net over 200 m drops ~5 m; the game adds the arc). OutTti seconds.
			 */
			Vec3 Lead(const Vec3& From, const Vec3& To, const Vec3& Vel, double Speed, double* OutTti);

			// --- the lure-ring -------------------------------------------------------------------------------------

			struct Ring
			{
				Vec3 Centre;                   // the lure (the seal pup) on the strand
				double RadiusM = 38.0;         // the net staked under the surface round it
				bool bSprung = false;
				bool bCut = false;             // he cut the tether from the edge (the pup let go, the ring empty)
			};
			/** He came down (landed, plunged) inside the ring. */
			bool InsideRing(const Ring& R, const Vec3& DragonPos, double DragonAglM);
			/** He is at the ring's edge, on his feet or low, within 5 m of the tether's stake (the counter: cut it). */
			bool AtTether(const Ring& R, const Vec3& StakePos, const Vec3& DragonPos, double DragonAglM);

			// --- hides and decoys -------------------------------------------------------------------------------------

			struct Hide
			{
				Vec3 Pos;
				double YawRad = 0.0;
				double Wet01 = 1.0;            // soaked at dawn; dries in sun and wind
			};
			/** Dries a hide: sun (0..1 how strong) and wind m/s over Hours of game time. */
			void DryHide(Hide& H, double Sun01, double WindMS, double Hours);
			/** A spark at P: true when a wet hide (Wet01 > 0.35) within 3.5 m takes it (the crew behind are untouched). */
			bool HideTakesSpark(const Hide& H, const Vec3& P);
		}
	}
}
