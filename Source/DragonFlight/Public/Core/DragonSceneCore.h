#pragma once

// UE-free (see DragonCoreTypes.h). JSON shot-script cutscenes (SYS_Tech §8): the data model and a
// PURE camera evaluation, camera = f(scene, t, anchor, dragon). Being pure is what makes every scene
// an AutoShot test: the same t gives the same framing on every run.

#include "Core/DragonCoreTypes.h"
#include "Core/DragonJson.h"
#include <string>
#include <vector>

namespace DragonCore
{
	enum class SceneEase : uint8_t { Linear, In, Out, InOut };
	SceneEase EaseFromName(const std::string& Name);   // "linear", "in", "out", "inout" (default inout)
	/** Smoothstep-style easing of T in [0,1]. */
	double ApplyEase(SceneEase E, double T);

	enum class ShotMode : uint8_t
	{
		Rail,       // camera moves From -> To
		Orbit,      // camera circles a centre: radius, height, degrees From -> To
		Static      // camera holds at From
	};

	/**
	 * One shot. Positions are ANCHOR-LOCAL metres: X forward along the anchor's yaw, Y right, Z up
	 * (AnchorToWorld). LookAt: a local point, or the dragon (+ LookOffset in world axes).
	 */
	struct SceneShot
	{
		double StartS = 0.0;
		double DurS = 1.0;
		ShotMode Mode = ShotMode::Static;
		Vec3 From, To;                     // Rail / Static (From)
		bool bOrbitDragon = false;         // Orbit centre: the dragon, else OrbitCentre (local)
		Vec3 OrbitCentre;
		double OrbitRadius = 20.0, OrbitHeight = 5.0, OrbitFromDeg = 0.0, OrbitToDeg = 90.0;   // degrees in the anchor frame (0 = anchor forward)
		bool bLookAtDragon = true;
		Vec3 LookAt;                       // local, when not at the dragon
		Vec3 LookOffset = Vec3(0.0, 0.0, 1.5);
		double FovFrom = 50.0, FovTo = 50.0;
		SceneEase Ease = SceneEase::InOut;
	};

	/** A timed event. One key per event object in JSON (besides "t"). */
	struct SceneEvent
	{
		double AtS = 0.0;
		std::string Type;                  // "say", "fade", "letterbox", "log", "dragon"
		std::string Id;                    // say: line id; log: text
		double Value = 0.0;                // fade: target 0..1; letterbox: 0/1
		double DurS = 0.0;                 // fade / letterbox time
		Json Raw;                          // the whole event object (dragon scripts, future types)
	};

	/** How the scene places the dragon when it starts. */
	struct SceneDragon
	{
		std::string Mode = "keep";         // "keep" (leave him), "air" (hover), "ground" (stand), "hidden" (M2+)
		Vec3 At;                           // local
		double YawDeg = 0.0;               // relative to the anchor's yaw
		double SpeedMS = 0.0;              // "air": flight speed (0 hover)
	};

	struct SceneData
	{
		std::string Id;
		double DurationS = 5.0;
		double SkipToS = -1.0;             // where hold-to-skip lands (-1: the end); events in (t, SkipTo] are NOT fired except fades
		bool bLetterbox = true;
		bool bHasSky = false;
		double Hour = 12.0;
		std::string Weather;               // "" keep
		std::string AnchorRef = "dragon";  // "dragon" (where he is when it starts), "home", "spawn", "isle:<id>", or [x,y,z]
		bool bAnchorLiteral = false;
		Vec3 AnchorLiteral;
		double AnchorYawDeg = 0.0;         // UE yaw of local +X; "dragon" anchors add his heading
		SceneDragon Dragon;
		std::vector<SceneShot> Shots;      // sorted by StartS
		std::vector<SceneEvent> Events;    // sorted by AtS

		/** Parses one scene file (IMPL_M1AB.md §5.5). Context prefixes errors. */
		static bool FromJson(const Json& J, SceneData& Out, const std::string& Context, std::vector<std::string>& OutErrors);
	};

	struct CameraPose
	{
		Vec3 PosM;                         // world metres, UE axes
		Vec3 LookAtM;
		double FovDeg = 50.0;
		int ShotIndex = -1;                // -1: no shot covers T (before the first: the first; after the last: the last, held)
	};

	/** Local (anchor frame) to world. */
	Vec3 AnchorToWorld(const Vec3& Local, const Vec3& AnchorM, double AnchorYawDeg);

	/** The camera at time T (clamped into the shot that covers it). DragonM: the dragon's position now. */
	CameraPose EvaluateCamera(const SceneData& Scene, double T, const Vec3& AnchorM, double AnchorYawDeg, const Vec3& DragonM);

	/** Events with T0 < AtS <= T1 (T0 < 0 includes events at 0), in order. */
	void EventsBetween(const SceneData& Scene, double T0, double T1, std::vector<const SceneEvent*>& Out);
}
