#include "Core/DragonSceneCore.h"

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <initializer_list>

// UE-free (IMPL_M1AB.md §2). Scene files (§5.5) and the pure camera function. Tested by
// Tests/Core/test_scene.cpp. Purity matters: AutoShot's scene_test_* frames are compared between
// runs, so nothing here may read a clock, a random number or state left from a previous call.

namespace DragonCore
{
	namespace
	{
		void CheckKeys(const Json& Obj, std::initializer_list<const char*> Allowed, const std::string& Where, std::vector<std::string>& OutErrors)
		{
			for (size_t I = 0; I < Obj.Size(); ++I)
			{
				const std::string& Key = Obj.KeyAt(I);
				if (Key == "_note") continue;
				bool bKnown = false;
				for (const char* A : Allowed)
				{
					if (Key == A) { bKnown = true; break; }
				}
				if (!bKnown) OutErrors.push_back(Where + ": unknown key '" + Key + "'");
			}
		}

		/** [x, y] or [x, y, z] in metres (a missing z is 0). */
		bool ReadVec(const Json& V, Vec3& Out)
		{
			if (!V.IsArray() || V.Size() < 2 || V.Size() > 3) return false;
			for (size_t I = 0; I < V.Size(); ++I)
				if (!V[I].IsNumber()) return false;
			Out = Vec3(V[0].AsNumber(), V[1].AsNumber(), V.Size() > 2 ? V[2].AsNumber() : 0.0);
			return true;
		}

		bool RequireVec(const Json& Obj, const char* Key, Vec3& Out, const std::string& Where, std::vector<std::string>& OutErrors)
		{
			if (ReadVec(Obj[Key], Out)) return true;
			OutErrors.push_back(Where + ": '" + Key + "' must be [x, y] or [x, y, z] in metres");
			return false;
		}

		/** Optional number in [Lo, Hi]; absent keeps Out. */
		bool ReadNum(const Json& Obj, const char* Key, double& Out, double Lo, double Hi, const std::string& Where, std::vector<std::string>& OutErrors)
		{
			const Json* V = Obj.Find(Key);
			if (!V) return true;
			if (!V->IsNumber() || V->AsNumber() < Lo || V->AsNumber() > Hi)
			{
				char Buf[64];
				std::snprintf(Buf, sizeof(Buf), "a number %g..%g", Lo, Hi);
				OutErrors.push_back(Where + ": '" + Key + "' must be " + Buf);
				return false;
			}
			Out = V->AsNumber();
			return true;
		}

		bool IsKnownWeather(const std::string& W)
		{
			std::string L = W;
			for (char& C : L)
				if (C >= 'A' && C <= 'Z') C = static_cast<char>(C - 'A' + 'a');
			for (const char* K : { "clear", "fair", "overcast", "rain", "storm", "fog" })
				if (L == K) return true;
			return false;
		}

		bool ParseShot(const Json& S, SceneShot& Out, double SceneDur, const std::string& Where, std::vector<std::string>& OutErrors)
		{
			const size_t Before = OutErrors.size();
			if (!S.IsObject()) { OutErrors.push_back(Where + " must be an object"); return false; }
			CheckKeys(S, { "t", "dur", "rail", "orbit", "static", "lookAt", "lookOffset", "fov", "ease" }, Where, OutErrors);

			if (!S["t"].IsNumber() || S["t"].AsNumber() < 0.0 || S["t"].AsNumber() > SceneDur) OutErrors.push_back(Where + ": 't' must be a number 0..duration");
			else Out.StartS = S["t"].AsNumber();
			if (!S["dur"].IsNumber() || S["dur"].AsNumber() <= 0.0) OutErrors.push_back(Where + ": 'dur' must be a positive number");
			else Out.DurS = S["dur"].AsNumber();

			const int Modes = (S.Has("rail") ? 1 : 0) + (S.Has("orbit") ? 1 : 0) + (S.Has("static") ? 1 : 0);
			if (Modes != 1) OutErrors.push_back(Where + ": needs exactly one of 'rail', 'orbit', 'static'");
			bool bLookGiven = S.Has("lookAt");
			if (const Json* R = S.Find("rail"))
			{
				Out.Mode = ShotMode::Rail;
				const std::string W = Where + ".rail";
				if (!R->IsObject()) OutErrors.push_back(W + " must be an object");
				else
				{
					CheckKeys(*R, { "from", "to" }, W, OutErrors);
					RequireVec(*R, "from", Out.From, W, OutErrors);
					RequireVec(*R, "to", Out.To, W, OutErrors);
				}
			}
			else if (const Json* O = S.Find("orbit"))
			{
				Out.Mode = ShotMode::Orbit;
				const std::string W = Where + ".orbit";
				if (!O->IsObject()) OutErrors.push_back(W + " must be an object");
				else
				{
					CheckKeys(*O, { "centre", "radius", "height", "from", "to" }, W, OutErrors);
					const Json& C = (*O)["centre"];
					if (C.IsNull() || (C.IsString() && C.AsString() == "dragon")) Out.bOrbitDragon = true;
					else if (ReadVec(C, Out.OrbitCentre)) Out.bOrbitDragon = false;
					else OutErrors.push_back(W + ": 'centre' must be \"dragon\" or [x, y, z]");
					ReadNum(*O, "radius", Out.OrbitRadius, 0.01, 1e6, W, OutErrors);
					ReadNum(*O, "height", Out.OrbitHeight, -1e5, 1e5, W, OutErrors);
					ReadNum(*O, "from", Out.OrbitFromDeg, -3600.0, 3600.0, W, OutErrors);
					ReadNum(*O, "to", Out.OrbitToDeg, -3600.0, 3600.0, W, OutErrors);
					// An orbit round a fixed point looks at that point unless told otherwise.
					if (!bLookGiven && !Out.bOrbitDragon)
					{
						Out.bLookAtDragon = false;
						Out.LookAt = Out.OrbitCentre;
					}
				}
			}
			else if (const Json* St = S.Find("static"))
			{
				Out.Mode = ShotMode::Static;
				const std::string W = Where + ".static";
				if (!St->IsObject()) OutErrors.push_back(W + " must be an object");
				else
				{
					CheckKeys(*St, { "at" }, W, OutErrors);
					if (RequireVec(*St, "at", Out.From, W, OutErrors)) Out.To = Out.From;
				}
			}

			if (bLookGiven)
			{
				const Json& L = S["lookAt"];
				if (L.IsString() && L.AsString() == "dragon") Out.bLookAtDragon = true;
				else if (ReadVec(L, Out.LookAt)) Out.bLookAtDragon = false;
				else OutErrors.push_back(Where + ": 'lookAt' must be \"dragon\" or [x, y, z]");
			}
			if (S.Has("lookOffset")) RequireVec(S, "lookOffset", Out.LookOffset, Where, OutErrors);

			if (const Json* F = S.Find("fov"))
			{
				auto Good = [](const Json& V) { return V.IsNumber() && V.AsNumber() >= 5.0 && V.AsNumber() <= 170.0; };
				if (Good(*F)) Out.FovFrom = Out.FovTo = F->AsNumber();
				else if (F->IsArray() && F->Size() == 2 && Good((*F)[0]) && Good((*F)[1]))
				{
					Out.FovFrom = (*F)[0].AsNumber();
					Out.FovTo = (*F)[1].AsNumber();
				}
				else OutErrors.push_back(Where + ": 'fov' must be degrees 5..170 or [from, to]");
			}
			if (const Json* E = S.Find("ease"))
			{
				const std::string N = E->AsString();
				if (!E->IsString() || (N != "linear" && N != "in" && N != "out" && N != "inout")) OutErrors.push_back(Where + ": 'ease' must be \"linear\", \"in\", \"out\" or \"inout\"");
				else Out.Ease = EaseFromName(N);
			}
			return OutErrors.size() == Before;
		}

		bool ParseEvent(const Json& E, SceneEvent& Out, double SceneDur, const std::string& Where, std::vector<std::string>& OutErrors)
		{
			const size_t Before = OutErrors.size();
			if (!E.IsObject()) { OutErrors.push_back(Where + " must be an object"); return false; }
			CheckKeys(E, { "t", "say", "fade", "letterbox", "log", "dragon", "sfx", "cast", "uncast", "beacon", "music", "lamp" }, Where, OutErrors);
			if (!E["t"].IsNumber() || E["t"].AsNumber() < 0.0 || E["t"].AsNumber() > SceneDur) OutErrors.push_back(Where + ": 't' must be a number 0..duration");
			else Out.AtS = E["t"].AsNumber();
			Out.Raw = E;

			int Kinds = 0;
			for (const char* K : { "say", "fade", "letterbox", "log", "dragon", "sfx", "cast", "uncast", "beacon", "music", "lamp" })
				if (E.Has(K)) { ++Kinds; Out.Type = K; }
			if (Kinds != 1)
			{
				OutErrors.push_back(Where + ": needs exactly one of 'say', 'fade', 'letterbox', 'log', 'dragon', 'sfx', 'cast', 'uncast', 'beacon', 'music', 'lamp'");
				return false;
			}
			const Json& V = E[Out.Type];
			if (Out.Type == "sfx" || Out.Type == "uncast" || Out.Type == "music")
			{
				// M5 (IMPL_M5 §3.4): a story sound ("horn_lyngey", "calving", "bell", "bark"), a story person
				// leaving ("*" all), the music director's state. Kept as Id; the director plays them.
				if (!V.IsString() || V.AsString().empty()) OutErrors.push_back(Where + ": '" + Out.Type + "' must be a non-empty string");
				else Out.Id = V.AsString();
			}
			else if (Out.Type == "cast")
			{
				// {"id","at":[local x,y,z],"yaw":deg (anchor frame),"act","body","to":[local],"speed":m/s}
				const std::string W = Where + ".cast";
				if (!V.IsObject()) OutErrors.push_back(W + " must be an object");
				else
				{
					CheckKeys(V, { "id", "at", "yaw", "act", "body", "to", "speed" }, W, OutErrors);
					if (!V["id"].IsString() || V["id"].AsString().empty()) OutErrors.push_back(W + ": 'id' (a string) is required");
					else Out.Id = V["id"].AsString();
					Vec3 Tmp;
					if (!ReadVec(V["at"], Tmp)) OutErrors.push_back(W + ": 'at' must be [x, y, z] (anchor-local metres)");
					if (V.Has("to") && !ReadVec(V["to"], Tmp)) OutErrors.push_back(W + ": 'to' must be [x, y, z] (anchor-local metres)");
				}
			}
			else if (Out.Type == "lamp")
			{
				// FIX_Pass2: a light the scene holds (a lantern, a fire's glow): {"at":[local x,y,z],"cd":candela,"r":metres,
				// "color":[r,g,b]} until the scene ends, or {"off":true}. Id: "on" / "off".
				const std::string W = Where + ".lamp";
				if (!V.IsObject()) OutErrors.push_back(W + " must be an object");
				else
				{
					CheckKeys(V, { "at", "cd", "r", "color", "off" }, W, OutErrors);
					Vec3 Tmp;
					const bool bOff = V["off"].IsBool() && V["off"].AsBool();
					Out.Id = bOff ? "off" : "on";
					if (!bOff && !ReadVec(V["at"], Tmp)) OutErrors.push_back(W + ": 'at' must be [x, y, z] (anchor-local metres)");
					if (V.Has("cd") && (!V["cd"].IsNumber() || V["cd"].AsNumber() <= 0.0 || V["cd"].AsNumber() > 5000.0)) OutErrors.push_back(W + ": 'cd' must be 0..5000");
					if (V.Has("r") && (!V["r"].IsNumber() || V["r"].AsNumber() <= 0.0 || V["r"].AsNumber() > 500.0)) OutErrors.push_back(W + ": 'r' must be 0..500 m");
					if (V.Has("color") && !ReadVec(V["color"], Tmp)) OutErrors.push_back(W + ": 'color' must be [r, g, b]");
				}
			}
			else if (Out.Type == "beacon")
			{
				const std::string W = Where + ".beacon";
				if (!V.IsObject()) OutErrors.push_back(W + " must be {\"id\": place, \"lit\": true|false}");
				else
				{
					CheckKeys(V, { "id", "lit" }, W, OutErrors);
					if (!V["id"].IsString() || V["id"].AsString().empty()) OutErrors.push_back(W + ": 'id' (a string) is required");
					else Out.Id = V["id"].AsString();
					if (!V["lit"].IsBool()) OutErrors.push_back(W + ": 'lit' must be true or false");
					else Out.Value = V["lit"].AsBool() ? 1.0 : 0.0;
				}
			}
			else if (Out.Type == "say" || Out.Type == "log")
			{
				if (!V.IsString() || V.AsString().empty()) OutErrors.push_back(Where + ": '" + Out.Type + "' must be a non-empty string");
				else Out.Id = V.AsString();
			}
			else if (Out.Type == "fade" || Out.Type == "letterbox")
			{
				const std::string W = Where + "." + Out.Type;
				if (!V.IsObject()) OutErrors.push_back(W + " must be an object {\"to\": 0..1, \"dur\": seconds}");
				else
				{
					CheckKeys(V, { "to", "dur" }, W, OutErrors);
					if (!V["to"].IsNumber() || V["to"].AsNumber() < 0.0 || V["to"].AsNumber() > 1.0) OutErrors.push_back(W + ": 'to' must be a number 0..1");
					else Out.Value = V["to"].AsNumber();
					ReadNum(V, "dur", Out.DurS, 0.0, 600.0, W, OutErrors);
				}
			}
			else if (Out.Type == "dragon")
			{
				// M5: re-pose him mid-scene: {"mode":"air"|"ground","at":[local],"yaw":deg,"speed":m/s}.
				const std::string W = Where + ".dragon";
				if (!V.IsObject()) OutErrors.push_back(W + " must be an object");
				else
				{
					CheckKeys(V, { "mode", "at", "yaw", "speed" }, W, OutErrors);
					Vec3 Tmp;
					if (!ReadVec(V["at"], Tmp)) OutErrors.push_back(W + ": 'at' must be [x, y, z] (anchor-local metres)");
					if (V.Has("mode") && !(V["mode"].IsString() && (V["mode"].AsString() == "air" || V["mode"].AsString() == "ground")))
						OutErrors.push_back(W + ": 'mode' must be \"air\" or \"ground\"");
				}
			}
			return OutErrors.size() == Before;
		}
	}

	SceneEase EaseFromName(const std::string& Name)
	{
		if (Name == "linear") return SceneEase::Linear;
		if (Name == "in") return SceneEase::In;
		if (Name == "out") return SceneEase::Out;
		return SceneEase::InOut;
	}

	double ApplyEase(SceneEase E, double T)
	{
		T = Clamp(T, 0.0, 1.0);
		switch (E)
		{
		case SceneEase::Linear: return T;
		case SceneEase::In: return T * T;
		case SceneEase::Out: return 1.0 - (1.0 - T) * (1.0 - T);
		case SceneEase::InOut: return T * T * (3.0 - 2.0 * T);
		}
		return T;
	}

	bool SceneData::FromJson(const Json& J, SceneData& Out, const std::string& Context, std::vector<std::string>& OutErrors)
	{
		const size_t Before = OutErrors.size();
		Out = SceneData();
		if (!J.IsObject())
		{
			OutErrors.push_back(Context + ": a scene must be a JSON object");
			return false;
		}
		CheckKeys(J, { "format", "id", "duration", "skipTo", "letterbox", "anchor", "sky", "dragon", "shots", "events" }, Context, OutErrors);
		if (!J["format"].IsNumber() || J.Int("format") != 1) OutErrors.push_back(Context + ": 'format' must be 1");
		if (!J["id"].IsString() || J["id"].AsString().empty()) OutErrors.push_back(Context + ": 'id' must be the scene id");
		else Out.Id = J["id"].AsString();
		if (!J["duration"].IsNumber() || J["duration"].AsNumber() <= 0.0) OutErrors.push_back(Context + ": 'duration' must be a positive number of seconds");
		else Out.DurationS = J["duration"].AsNumber();
		if (J.Has("skipTo")) ReadNum(J, "skipTo", Out.SkipToS, 0.0, Out.DurationS, Context, OutErrors);
		if (J.Has("letterbox"))
		{
			if (!J["letterbox"].IsBool()) OutErrors.push_back(Context + ": 'letterbox' must be true or false");
			else Out.bLetterbox = J["letterbox"].AsBool();
		}

		if (const Json* A = J.Find("anchor"))
		{
			const std::string W = Context + ": anchor";
			if (!A->IsObject()) OutErrors.push_back(W + " must be an object");
			else
			{
				CheckKeys(*A, { "at", "yaw" }, W, OutErrors);
				const Json& At = (*A)["at"];
				if (At.IsNull()) Out.AnchorRef = "dragon";
				else if (At.IsString())
				{
					const std::string& R = At.AsString();
					const bool bIsle = R.size() > 5 && R.compare(0, 5, "isle:") == 0;
					// M5: "lair:<id>[.part]" (its facing is added to the yaw) and "place:<Places.json id>".
					const bool bWorld = (R.size() > 5 && R.compare(0, 5, "lair:") == 0) || (R.size() > 6 && R.compare(0, 6, "place:") == 0);
					if (R == "dragon" || R == "home" || R == "spawn" || bIsle || bWorld) Out.AnchorRef = R;
					else OutErrors.push_back(W + ": 'at' must be \"dragon\", \"home\", \"spawn\", \"isle:<id>\", \"lair:<id>\", \"place:<id>\" or [x, y, z]");
				}
				else if (ReadVec(At, Out.AnchorLiteral))
				{
					Out.bAnchorLiteral = true;
					Out.AnchorRef.clear();
				}
				else OutErrors.push_back(W + ": 'at' must be \"dragon\", \"home\", \"spawn\", \"isle:<id>\" or [x, y, z]");
				ReadNum(*A, "yaw", Out.AnchorYawDeg, -3600.0, 3600.0, W, OutErrors);
			}
		}

		if (const Json* Sk = J.Find("sky"))
		{
			const std::string W = Context + ": sky";
			if (!Sk->IsObject()) OutErrors.push_back(W + " must be an object");
			else
			{
				CheckKeys(*Sk, { "hour", "weather" }, W, OutErrors);
				Out.bHasSky = true;
				ReadNum(*Sk, "hour", Out.Hour, 0.0, 24.0, W, OutErrors);
				if (const Json* Wx = Sk->Find("weather"))
				{
					if (!Wx->IsString() || !IsKnownWeather(Wx->AsString())) OutErrors.push_back(W + ": 'weather' must be clear, fair, overcast, rain, storm or fog");
					else Out.Weather = Wx->AsString();
				}
			}
		}

		if (const Json* D = J.Find("dragon"))
		{
			const std::string W = Context + ": dragon";
			if (!D->IsObject()) OutErrors.push_back(W + " must be an object");
			else
			{
				CheckKeys(*D, { "mode", "at", "yaw", "speed" }, W, OutErrors);
				const std::string Mode = D->Str("mode", "keep");
				if (D->Has("mode") && !(*D)["mode"].IsString()) OutErrors.push_back(W + ": 'mode' must be a string");
				else if (Mode != "keep" && Mode != "air" && Mode != "ground") OutErrors.push_back(W + ": 'mode' must be \"keep\", \"air\" or \"ground\"");
				else Out.Dragon.Mode = Mode;
				if (Out.Dragon.Mode != "keep") RequireVec(*D, "at", Out.Dragon.At, W, OutErrors);
				else if (D->Has("at")) RequireVec(*D, "at", Out.Dragon.At, W, OutErrors);
				ReadNum(*D, "yaw", Out.Dragon.YawDeg, -3600.0, 3600.0, W, OutErrors);
				ReadNum(*D, "speed", Out.Dragon.SpeedMS, 0.0, 400.0, W, OutErrors);
			}
		}

		const Json& Shots = J["shots"];
		if (!Shots.IsArray() || Shots.Size() == 0) OutErrors.push_back(Context + ": 'shots' must be a non-empty array");
		for (size_t I = 0; I < Shots.Size() && Shots.IsArray(); ++I)
		{
			SceneShot Shot;
			if (ParseShot(Shots[I], Shot, Out.DurationS, Context + ": shots[" + std::to_string(I) + "]", OutErrors)) Out.Shots.push_back(Shot);
		}
		if (const Json* Events = J.Find("events"))
		{
			if (!Events->IsArray()) OutErrors.push_back(Context + ": 'events' must be an array");
			for (size_t I = 0; I < Events->Size() && Events->IsArray(); ++I)
			{
				SceneEvent Ev;
				if (ParseEvent((*Events)[I], Ev, Out.DurationS, Context + ": events[" + std::to_string(I) + "]", OutErrors)) Out.Events.push_back(Ev);
			}
		}

		// Stable: two events at the same time keep their file order (a fade-out then a line).
		std::stable_sort(Out.Shots.begin(), Out.Shots.end(), [](const SceneShot& A, const SceneShot& B) { return A.StartS < B.StartS; });
		std::stable_sort(Out.Events.begin(), Out.Events.end(), [](const SceneEvent& A, const SceneEvent& B) { return A.AtS < B.AtS; });
		return OutErrors.size() == Before;
	}

	Vec3 AnchorToWorld(const Vec3& Local, const Vec3& AnchorM, double AnchorYawDeg)
	{
		// UE yaw turns +X toward +Y. Forward = (cos, sin); right of forward (Z up, left-handed UE) = (-sin, cos).
		const double R = AnchorYawDeg * Pi / 180.0;
		const double C = std::cos(R), S = std::sin(R);
		return Vec3(AnchorM.X + Local.X * C - Local.Y * S,
		            AnchorM.Y + Local.X * S + Local.Y * C,
		            AnchorM.Z + Local.Z);
	}

	CameraPose EvaluateCamera(const SceneData& Scene, double T, const Vec3& AnchorM, double AnchorYawDeg, const Vec3& DragonM)
	{
		CameraPose Pose;
		if (Scene.Shots.empty())
		{
			Pose.PosM = AnchorM + Vec3(0.0, 0.0, 2.0);
			Pose.LookAtM = DragonM;
			return Pose;
		}

		// The shot in charge: the last one that has started (the first one before any has).
		size_t Index = 0;
		for (size_t I = 0; I < Scene.Shots.size(); ++I)
			if (Scene.Shots[I].StartS <= T) Index = I;
		const SceneShot& Shot = Scene.Shots[Index];
		const double Local = T - Shot.StartS;
		const bool bCovered = Local >= 0.0 && Local <= Shot.DurS;
		Pose.ShotIndex = bCovered ? static_cast<int>(Index) : -1;

		const double U = Shot.DurS > 0.0 ? Clamp(Local / Shot.DurS, 0.0, 1.0) : 1.0;
		const double E = ApplyEase(Shot.Ease, U);

		switch (Shot.Mode)
		{
		case ShotMode::Rail:
			Pose.PosM = AnchorToWorld(Lerp(Shot.From, Shot.To, E), AnchorM, AnchorYawDeg);
			break;
		case ShotMode::Static:
			Pose.PosM = AnchorToWorld(Shot.From, AnchorM, AnchorYawDeg);
			break;
		case ShotMode::Orbit:
		{
			const Vec3 Centre = Shot.bOrbitDragon ? DragonM : AnchorToWorld(Shot.OrbitCentre, AnchorM, AnchorYawDeg);
			const double A = Lerp(Shot.OrbitFromDeg, Shot.OrbitToDeg, E) * Pi / 180.0;
			// The orbit angle lives in the anchor frame: rotate the local offset, do not translate it.
			const Vec3 Offset = AnchorToWorld(Vec3(std::cos(A) * Shot.OrbitRadius, std::sin(A) * Shot.OrbitRadius, Shot.OrbitHeight), Vec3(), AnchorYawDeg);
			Pose.PosM = Centre + Offset;
			break;
		}
		}

		Pose.LookAtM = Shot.bLookAtDragon ? DragonM + Shot.LookOffset : AnchorToWorld(Shot.LookAt, AnchorM, AnchorYawDeg);
		Pose.FovDeg = Lerp(Shot.FovFrom, Shot.FovTo, E);
		return Pose;
	}

	void EventsBetween(const SceneData& Scene, double T0, double T1, std::vector<const SceneEvent*>& Out)
	{
		Out.clear();
		for (const SceneEvent& E : Scene.Events)
			if (E.AtS > T0 && E.AtS <= T1) Out.push_back(&E);
	}
}
