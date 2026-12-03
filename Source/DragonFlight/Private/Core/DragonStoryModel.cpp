#include "Core/DragonStoryModel.h"

#include <algorithm>
#include <initializer_list>
#include <map>
#include <set>
#include <utility>

namespace DragonCore
{
	namespace
	{
		/** Every loader ignores "_note" (IMPL §5.1). */
		bool IsNote(const std::string& Key) { return Key == "_note"; }

		bool SetError(std::string* OutError, const std::string& Msg)
		{
			if (OutError) *OutError = Msg;
			return false;
		}

		bool Contains(std::initializer_list<const char*> Names, const std::string& Key)
		{
			for (const char* N : Names)
				if (Key == N) return true;
			return false;
		}

		bool Contains(const std::vector<std::string>& Names, const std::string& Key)
		{
			return std::find(Names.begin(), Names.end(), Key) != Names.end();
		}

		/** The first member of Obj not in Known (and not "_note"), or "" when all are known. */
		std::string FirstUnknown(const Json& Obj, std::initializer_list<const char*> Known)
		{
			for (size_t i = 0; i < Obj.Size(); ++i)
				if (!IsNote(Obj.KeyAt(i)) && !Contains(Known, Obj.KeyAt(i))) return Obj.KeyAt(i);
			return std::string();
		}

		bool IsWeatherName(const std::string& W)
		{
			return W == "clear" || W == "fair" || W == "overcast" || W == "rain" || W == "storm" || W == "fog";
		}

		bool ParseSky(const Json& J, SkySpec& Out, std::string* OutError)
		{
			Out = SkySpec();
			if (!J.IsObject()) return SetError(OutError, "sky: must be an object");
			const std::string U = FirstUnknown(J, { "hour", "weather", "lockWeather", "hold" });
			if (!U.empty()) return SetError(OutError, "sky: unknown key '" + U + "'");
			if (const Json* H = J.Find("hour"))
			{
				if (!H->IsNumber() || H->AsNumber() < 0.0 || H->AsNumber() >= 24.0) return SetError(OutError, "sky: 'hour' must be a number in [0, 24)");
				Out.bHasHour = true;
				Out.Hour = H->AsNumber();
			}
			if (const Json* W = J.Find("weather"))
			{
				if (!W->IsString() || !IsWeatherName(W->AsString())) return SetError(OutError, "sky: 'weather' must be one of clear, fair, overcast, rain, storm, fog");
				Out.Weather = W->AsString();
			}
			if (const Json* L = J.Find("lockWeather"))
			{
				if (!L->IsBool()) return SetError(OutError, "sky: 'lockWeather' must be true or false");
				Out.bLockWeather = L->AsBool();
			}
			if (const Json* H = J.Find("hold"))
			{
				if (!H->IsBool()) return SetError(OutError, "sky: 'hold' must be true or false");
				Out.bHold = H->AsBool();
				Out.bHasHold = true;
			}
			if (Out.bLockWeather && Out.Weather.empty()) return SetError(OutError, "sky: 'lockWeather' needs a 'weather'");
			return true;
		}

		bool ReadPoint(const Json& Obj, const char* Key, PointRef& Out, std::string* OutError)
		{
			std::string Err;
			if (!PointRef::FromJson(Obj.Get(Key), Out, &Err)) return SetError(OutError, std::string("'") + Key + "': " + Err);
			return true;
		}

		bool ReadIdString(const Json& V, const char* What, std::string& Out, std::string* OutError)
		{
			if (!V.IsString() || V.AsString().empty()) return SetError(OutError, std::string(What) + ": must be a non-empty string");
			Out = V.AsString();
			return true;
		}

		bool ParseOne(const std::string& Key, const Json& V, std::vector<Action>& Out, std::string* OutError)
		{
			Action A;
			if (Key == "say" || Key == "scene" || Key == "unmarker" || Key == "journal" || Key == "hoard" || Key == "discover")
			{
				A.Type = Key == "say" ? ActionType::Say : Key == "scene" ? ActionType::Scene : Key == "unmarker" ? ActionType::Unmarker
					: Key == "journal" ? ActionType::Journal : Key == "hoard" ? ActionType::Hoard : ActionType::Discover;
				if (!ReadIdString(V, Key.c_str(), A.Id, OutError)) return false;
				Out.push_back(std::move(A));
				return true;
			}
			if (Key == "checkpoint" || Key == "log")
			{
				if (!V.IsString()) return SetError(OutError, Key + ": must be a string");
				A.Type = Key == "log" ? ActionType::Log : ActionType::Checkpoint;
				if (A.Type == ActionType::Log) A.Text = V.AsString();
				else A.Id = V.AsString().empty() ? std::string("action") : V.AsString();
				Out.push_back(std::move(A));
				return true;
			}
			if (Key == "marker")
			{
				if (!V.IsObject()) return SetError(OutError, "marker: must be an object");
				const std::string U = FirstUnknown(V, { "id", "at", "label", "r", "precise" });
				if (!U.empty()) return SetError(OutError, "marker: unknown key '" + U + "'");
				A.Type = ActionType::Marker;
				if (!ReadIdString(V.Get("id"), "marker: 'id'", A.Id, OutError)) return false;
				if (A.Id == "*" || A.Id.find('.') != std::string::npos)
					return SetError(OutError, "marker: 'id' may not be '*' or contain '.' (reserved for the beats' own markers)");
				std::string Err;
				if (!ReadPoint(V, "at", A.At, &Err)) return SetError(OutError, "marker: " + Err);
				if (const Json* L = V.Find("label"))
				{
					if (!L->IsString()) return SetError(OutError, "marker: 'label' must be a string");
					A.Text = L->AsString();
				}
				if (const Json* R = V.Find("r"))
				{
					if (!R->IsNumber() || R->AsNumber() < 0.0) return SetError(OutError, "marker: 'r' must be a number >= 0");
					A.Value = R->AsNumber();
				}
				A.bFlag = true;
				if (const Json* P = V.Find("precise"))
				{
					if (!P->IsBool()) return SetError(OutError, "marker: 'precise' must be true or false");
					A.bFlag = P->AsBool();
				}
				Out.push_back(std::move(A));
				return true;
			}
			if (Key == "flag" || Key == "flagAdd")
			{
				if (!V.IsObject() || V.Size() == 0) return SetError(OutError, Key + ": must be an object {\"name\": value, ...}");
				for (size_t i = 0; i < V.Size(); ++i)
				{
					if (IsNote(V.KeyAt(i))) continue;
					const Json& N = V.ValueAt(i);
					if (!N.IsNumber() || N.AsNumber() != static_cast<double>(N.AsInt())) return SetError(OutError, Key + ": '" + V.KeyAt(i) + "' must be a whole number");
					Action F;
					F.Type = Key == "flag" ? ActionType::Flag : ActionType::FlagAdd;
					F.Id = V.KeyAt(i);
					F.Value = static_cast<double>(N.AsInt());
					Out.push_back(std::move(F));
				}
				return true;
			}
			if (Key == "regard")
			{
				if (!V.IsObject()) return SetError(OutError, "regard: must be {\"place\":id,\"delta\":n}");
				const std::string U = FirstUnknown(V, { "place", "delta" });
				if (!U.empty()) return SetError(OutError, "regard: unknown key '" + U + "'");
				A.Type = ActionType::Regard;
				if (!ReadIdString(V.Get("place"), "regard: 'place'", A.Id, OutError)) return false;
				if (!V.Get("delta").IsNumber()) return SetError(OutError, "regard: 'delta' must be a number");
				A.Value = V.Get("delta").AsNumber();
				Out.push_back(std::move(A));
				return true;
			}
			if (Key == "sky")
			{
				A.Type = ActionType::Sky;
				if (!ParseSky(V, A.Sky, OutError)) return false;
				Out.push_back(std::move(A));
				return true;
			}
			if (Key == "unlockWeather")
			{
				if (!V.IsBool() || !V.AsBool()) return SetError(OutError, "unlockWeather: must be true");
				A.Type = ActionType::UnlockWeather;
				Out.push_back(std::move(A));
				return true;
			}
			if (Key == "toast")
			{
				if (!V.IsObject()) return SetError(OutError, "toast: must be {\"kind\":..,\"text\":..}");
				const std::string U = FirstUnknown(V, { "kind", "text" });
				if (!U.empty()) return SetError(OutError, "toast: unknown key '" + U + "'");
				A.Type = ActionType::Toast;
				if (!ReadIdString(V.Get("kind"), "toast: 'kind'", A.Id, OutError)) return false;
				if (!ReadIdString(V.Get("text"), "toast: 'text'", A.Text, OutError)) return false;
				Out.push_back(std::move(A));
				return true;
			}
			if (Key == "teleport")
			{
				if (!V.IsObject()) return SetError(OutError, "teleport: must be an object");
				const std::string U = FirstUnknown(V, { "at", "yaw", "ground", "agl" });
				if (!U.empty()) return SetError(OutError, "teleport: unknown key '" + U + "'");
				A.Type = ActionType::Teleport;
				std::string Err;
				if (!ReadPoint(V, "at", A.At, &Err)) return SetError(OutError, "teleport: " + Err);
				if (const Json* Y = V.Find("yaw"))
				{
					if (!Y->IsNumber()) return SetError(OutError, "teleport: 'yaw' must be a number");
					A.YawDeg = Y->AsNumber();
				}
				A.bFlag = true;
				if (const Json* G = V.Find("ground"))
				{
					if (!G->IsBool()) return SetError(OutError, "teleport: 'ground' must be true or false");
					A.bFlag = G->AsBool();
				}
				A.Value = A.bFlag ? 0.0 : 30.0;
				if (const Json* G = V.Find("agl"))
				{
					if (!G->IsNumber() || G->AsNumber() < 0.0) return SetError(OutError, "teleport: 'agl' must be a number >= 0");
					A.Value = G->AsNumber();
				}
				Out.push_back(std::move(A));
				return true;
			}
			// --- M5 (IMPL_M5 §3.2) ---------------------------------------------------------
			if (Key == "rest" || Key == "music" || Key == "uncast" || Key == "deed" || Key == "sketch" || Key == "perch")
			{
				A.Type = Key == "rest" ? ActionType::Rest : Key == "music" ? ActionType::Music : Key == "uncast" ? ActionType::Uncast
					: Key == "deed" ? ActionType::Deed : Key == "sketch" ? ActionType::Sketch : ActionType::Perch;
				if (A.Type == ActionType::Perch)
				{
					if (!V.IsString()) return SetError(OutError, "perch: must be a perch id (\"\" = the nearest)");
					A.Id = V.AsString();
				}
				else if (!ReadIdString(V, Key.c_str(), A.Id, OutError)) return false;
				Out.push_back(std::move(A));
				return true;
			}
			// --- M6a (IMPL_M6 §5.1) -------------------------------------------------------
			if (Key == "hunt")
			{
				A.Type = ActionType::Hunt;
				if (!ReadIdString(V, "hunt", A.Id, OutError)) return false;
				static const char* const Cmds[] = { "quiet", "wake", "kennel", "hounds", "recall", "thoka", "off",
					// M6b (IMPL_M6 §19.1)
					"ketill:night", "ketill:day", "falcon:fonn", "falcon:recall", "dropnets:on", "dropnets:off", "lure:arm", "lure:off",
					"lure:spring", "relay:off", "douse:next", "boats:chase", "boats:home",
					// M8a (IMPL_M8 §5.1): Ch VI
					"myrey:brands", "myrey:off", "fire:douse", "fire:off", "fowlers:on", "fowlers:off", "capelin:on", "capelin:off",
					"storm:on", "storm:off", "kolbeinn:part", "kolbeinn:auto", "sinker:wash", "act2:off" };
				bool bKnown = A.Id.compare(0, 6, "reach:") == 0 || A.Id.compare(0, 5, "gear:") == 0 || A.Id.compare(0, 6, "snuff:") == 0
					|| A.Id.compare(0, 6, "relay:") == 0;
				for (const char* C : Cmds) bKnown = bKnown || A.Id == C;
				if (!bKnown) return SetError(OutError, "hunt: unknown command '" + A.Id + "' (reach:N, quiet, wake, kennel, hounds, recall, thoka, off, gear:<id>, ketill:night|day, snuff:N, falcon:fonn|recall, dropnets:on|off, lure:arm|off|spring, relay:<post>|off, douse:next, boats:chase|home; M8a: myrey:brands|off, fire:douse|off, fowlers:on|off, capelin:on|off, storm:on|off, kolbeinn:part|auto, sinker:wash, act2:off)");
				Out.push_back(std::move(A));
				return true;
			}
			if (Key == "chartInk")
			{
				if (!V.IsBool() || !V.AsBool()) return SetError(OutError, "chartInk: must be true");
				A.Type = ActionType::ChartInk;
				Out.push_back(std::move(A));
				return true;
			}
			if (Key == "beacon")
			{
				if (!V.IsObject()) return SetError(OutError, "beacon: must be {\"id\":place,\"lit\":true|false}");
				const std::string U = FirstUnknown(V, { "id", "lit" });
				if (!U.empty()) return SetError(OutError, "beacon: unknown key '" + U + "'");
				A.Type = ActionType::Beacon;
				if (!ReadIdString(V.Get("id"), "beacon: 'id'", A.Id, OutError)) return false;
				if (!V.Get("lit").IsBool()) return SetError(OutError, "beacon: 'lit' must be true or false");
				A.bFlag = V.Get("lit").AsBool();
				Out.push_back(std::move(A));
				return true;
			}
			if (Key == "cast")
			{
				if (!V.IsObject()) return SetError(OutError, "cast: must be an object");
				const std::string U = FirstUnknown(V, { "id", "at", "yaw", "act", "body" });
				if (!U.empty()) return SetError(OutError, "cast: unknown key '" + U + "'");
				A.Type = ActionType::Cast;
				if (!ReadIdString(V.Get("id"), "cast: 'id'", A.Id, OutError)) return false;
				if (A.Id == "*") return SetError(OutError, "cast: 'id' may not be '*'");
				std::string Err;
				if (!ReadPoint(V, "at", A.At, &Err)) return SetError(OutError, "cast: " + Err);
				if (const Json* Y = V.Find("yaw"))
				{
					if (!Y->IsNumber()) return SetError(OutError, "cast: 'yaw' must be a number");
					A.YawDeg = Y->AsNumber();
				}
				A.Text = "idle";
				if (const Json* Ac = V.Find("act"))
				{
					static const char* const Acts[] = { "idle", "walk", "tend", "sit", "work", "kneel", "point", "chat", "row", "stand", "brace", "lying", "cower" };
					bool bOk = Ac->IsString();
					if (bOk)
					{
						bOk = false;
						for (const char* N : Acts) bOk = bOk || Ac->AsString() == N;
					}
					if (!bOk) return SetError(OutError, "cast: 'act' must be one of idle, walk, tend, sit, work, kneel, point, chat, row, stand, brace, lying, cower");
					A.Text = Ac->AsString();
				}
				if (const Json* B = V.Find("body"))
				{
					if (!B->IsString()) return SetError(OutError, "cast: 'body' must be a string");
					A.Extra = B->AsString();
				}
				Out.push_back(std::move(A));
				return true;
			}
			if (Key == "needs")
			{
				if (!V.IsObject()) return SetError(OutError, "needs: must be {\"fed\":0..100,\"wet\":0..1}");
				const std::string U = FirstUnknown(V, { "fed", "wet" });
				if (!U.empty()) return SetError(OutError, "needs: unknown key '" + U + "'");
				A.Type = ActionType::Needs;
				A.Value = -1.0;
				if (const Json* F = V.Find("fed"))
				{
					if (!F->IsNumber() || F->AsNumber() < 0.0 || F->AsNumber() > 100.0) return SetError(OutError, "needs: 'fed' must be 0..100");
					A.Value = F->AsNumber();
				}
				if (const Json* W = V.Find("wet"))
				{
					if (!W->IsNumber() || W->AsNumber() < 0.0 || W->AsNumber() > 1.0) return SetError(OutError, "needs: 'wet' must be 0..1");
					A.Value2 = W->AsNumber();
				}
				Out.push_back(std::move(A));
				return true;
			}
			return SetError(OutError, "unknown action '" + Key + "'");
		}

		// --- beats ---------------------------------------------------------------------------

		/** Which "params" members each archetype takes (IMPL §5.3's table). */
		const std::vector<std::string>& AllowedParams(BeatType Type)
		{
			static const std::vector<std::string> None;
			static const std::vector<std::string> Search = { "at", "r", "aglMax", "warmth" };
			static const std::vector<std::string> Approach = { "at", "r", "speedMax", "scareR", "scareSpeed", "onScare" };
			static const std::vector<std::string> Recon = { "points", "r", "dwell", "need", "showMarks" };
			static const std::vector<std::string> Liberate = { "points", "r", "need", "hold", "grounded", "prompt" };
			static const std::vector<std::string> Escape = { "from", "distance", "timeLimit", "failGoto" };
			static const std::vector<std::string> ChoiceP = { "options", "default" };
			static const std::vector<std::string> Interact = { "at", "r", "hold", "grounded", "prompt" };
			static const std::vector<std::string> Inspect = { "points", "r", "restAt", "restR", "rest" };
			static const std::vector<std::string> Deliver = { "at", "r", "aglMax", "requireFlag" };
			static const std::vector<std::string> Listen = { "at", "r", "lines", "still", "gap" };
			switch (Type)
			{
			case BeatType::Custom: return None;
			case BeatType::Search: return Search;
			case BeatType::Approach: return Approach;
			case BeatType::Recon: return Recon;
			case BeatType::Liberate: return Liberate;
			case BeatType::Escape: return Escape;
			case BeatType::Choice: return ChoiceP;
			case BeatType::Interact: return Interact;
			case BeatType::Inspect: return Inspect;
			case BeatType::Deliver: return Deliver;
			case BeatType::Listen: return Listen;
			}
			return None;
		}

		/** Collects error messages with the "file: beat id: " prefix. */
		struct Errors
		{
			std::vector<std::string>& Out;
			std::string Prefix;
			size_t Start;

			Errors(std::vector<std::string>& InOut, std::string InPrefix) : Out(InOut), Prefix(std::move(InPrefix)), Start(InOut.size()) {}
			void Add(const std::string& Msg) { Out.push_back(Prefix + Msg); }
			bool Ok() const { return Out.size() == Start; }
		};

		bool NumberParam(const Json& V, const std::string& Key, double Min, double& Out, Errors& E)
		{
			if (!V.IsNumber()) { E.Add("params: '" + Key + "' must be a number"); return false; }
			if (V.AsNumber() < Min) { E.Add("params: '" + Key + "' must be >= " + std::to_string(static_cast<int>(Min))); return false; }
			Out = V.AsNumber();
			return true;
		}

		void ParseParams(const Json& P, Beat& B, Errors& E)
		{
			BeatParams& Out = B.Params;
			const std::vector<std::string>& Allowed = AllowedParams(B.Type);
			if (!P.IsNull() && !P.IsObject()) { E.Add("'params' must be an object"); return; }
			for (size_t i = 0; i < P.Size(); ++i)
			{
				const std::string& K = P.KeyAt(i);
				const Json& V = P.ValueAt(i);
				if (IsNote(K)) continue;
				if (!Contains(Allowed, K))
				{
					E.Add("params: '" + K + "' does not belong to a " + BeatTypeName(B.Type) + " beat");
					continue;
				}
				std::string Err;
				if (K == "at" || K == "restAt")
				{
					if (!PointRef::FromJson(V, K == "at" ? Out.At : Out.RestAt, &Err)) E.Add("params: '" + K + "': " + Err);
				}
				else if (K == "from")
				{
					if (V.IsString() && V.AsString() == "start") Out.bFromStart = true;
					else if (!PointRef::FromJson(V, Out.From, &Err)) E.Add("params: 'from': " + Err + " (or \"start\")");
				}
				else if (K == "r") NumberParam(V, K, 0.0, Out.R, E);
				else if (K == "aglMax") NumberParam(V, K, 0.0, Out.AglMax, E);
				else if (K == "speedMax") NumberParam(V, K, 0.0, Out.SpeedMax, E);
				else if (K == "scareR") NumberParam(V, K, 0.0, Out.ScareR, E);
				else if (K == "scareSpeed") NumberParam(V, K, 0.0, Out.ScareSpeed, E);
				else if (K == "dwell") NumberParam(V, K, 0.0, Out.DwellS, E);
				else if (K == "hold")
				{
					NumberParam(V, K, 0.0, Out.HoldS, E);
					// An interact beat is a press held this long: 0 would count it done on entry, from anywhere.
					if (B.Type == BeatType::Interact && V.IsNumber() && V.AsNumber() <= 0.0) E.Add("params: an interact beat's 'hold' must be more than 0 seconds");
				}
				else if (K == "restR") NumberParam(V, K, 0.0, Out.RestR, E);
				else if (K == "rest") NumberParam(V, K, 0.0, Out.RestS, E);
				else if (K == "distance") NumberParam(V, K, 1.0, Out.Distance, E);
				else if (K == "timeLimit") NumberParam(V, K, 0.0, Out.TimeLimitS, E);
				else if (K == "still") NumberParam(V, K, 0.0, Out.StillSpeed, E);
				else if (K == "gap") NumberParam(V, K, 0.0, Out.GapS, E);
				else if (K == "need")
				{
					if (!V.IsNumber() || V.AsNumber() < 0.0 || V.AsNumber() != static_cast<double>(V.AsInt())) E.Add("params: 'need' must be a whole number >= 0");
					else Out.Need = static_cast<int>(V.AsInt());
				}
				else if (K == "showMarks" || K == "grounded")
				{
					if (!V.IsBool()) E.Add("params: '" + K + "' must be true or false");
					else (K == "showMarks" ? Out.bShowMarks : Out.bGrounded) = V.AsBool();
				}
				else if (K == "prompt" || K == "failGoto" || K == "default" || K == "requireFlag")
				{
					if (!V.IsString()) { E.Add("params: '" + K + "' must be a string"); continue; }
					(K == "prompt" ? Out.Prompt : K == "failGoto" ? Out.FailGoto : K == "default" ? Out.DefaultOption : Out.RequireFlag) = V.AsString();
				}
				else if (K == "warmth")
				{
					if (!V.IsArray()) { E.Add("params: 'warmth' must be an array of {r, word}"); continue; }
					for (size_t w = 0; w < V.Size(); ++w)
					{
						const Json& Band = V[w];
						const std::string U = Band.IsObject() ? FirstUnknown(Band, { "r", "word" }) : std::string("?");
						if (!U.empty() || !Band["r"].IsNumber() || !Band["word"].IsString() || Band["word"].AsString().empty())
						{
							E.Add("params: warmth[" + std::to_string(w) + "] must be {\"r\": metres, \"word\": key}");
							continue;
						}
						Out.Warmth.push_back(WarmthBand{ Band["r"].AsNumber(), Band["word"].AsString() });
					}
					// widest first, so "the narrowest band he is inside" is the last match
					std::stable_sort(Out.Warmth.begin(), Out.Warmth.end(), [](const WarmthBand& A, const WarmthBand& Bb) { return A.R > Bb.R; });
				}
				else if (K == "onScare")
				{
					if (!Action::ParseList(V, Out.OnScare, &Err)) E.Add("params: onScare: " + Err);
				}
				else if (K == "points")
				{
					if (!V.IsArray() || V.Size() == 0) { E.Add("params: 'points' must be a non-empty array of points"); continue; }
					for (size_t p = 0; p < V.Size(); ++p)
					{
						PointRef Pt;
						if (!PointRef::FromJson(V[p], Pt, &Err)) E.Add("params: points[" + std::to_string(p) + "]: " + Err);
						else Out.Points.push_back(Pt);
					}
				}
				else if (K == "lines")
				{
					if (!V.IsArray() || V.Size() == 0) { E.Add("params: 'lines' must be a non-empty array of line ids"); continue; }
					for (size_t l = 0; l < V.Size(); ++l)
					{
						if (!V[l].IsString() || V[l].AsString().empty()) E.Add("params: lines[" + std::to_string(l) + "] must be a line id");
						else Out.Lines.push_back(V[l].AsString());
					}
				}
				else if (K == "options")
				{
					if (!V.IsArray() || V.Size() == 0) { E.Add("params: 'options' must be a non-empty array"); continue; }
					std::set<std::string> Ids;
					for (size_t o = 0; o < V.Size(); ++o)
					{
						const Json& Op = V[o];
						const std::string Where = "params: options[" + std::to_string(o) + "]: ";
						if (!Op.IsObject()) { E.Add(Where + "must be an object"); continue; }
						const std::string U = FirstUnknown(Op, { "id", "when", "goto", "prompt" });
						if (!U.empty()) { E.Add(Where + "unknown key '" + U + "'"); continue; }
						ChoiceOption C;
						C.Id = Op.Str("id");
						C.Goto = Op.Str("goto");
						C.Prompt = Op.Str("prompt");
						if (C.Id.empty()) E.Add(Where + "'id' (a string) is required");
						else if (!Ids.insert(C.Id).second) E.Add(Where + "duplicate id '" + C.Id + "'");
						if (C.Goto.empty()) E.Add(Where + "'goto' (a beat id) is required");
						if (!Op.Has("when")) E.Add(Where + "'when' is required");
						else if (!Cond::FromJson(Op["when"], C.When, &Err)) E.Add(Where + "when: " + Err);
						Out.Options.push_back(std::move(C));
					}
				}
			}
		}

		/** Checks what each archetype cannot run without (the never-soft-lock rules among them). */
		void CheckArchetype(const Beat& B, const Json& P, Errors& E)
		{
			const BeatParams& Pr = B.Params;
			switch (B.Type)
			{
			case BeatType::Custom:
				if (!B.bHasTrigger) E.Add("a custom beat needs a 'trigger'");
				break;
			case BeatType::Search:
				if (!P.Has("at")) E.Add("params: 'at' is required");
				if (B.Fall.AfterS <= 0.0) E.Add("a search beat needs 'fallback.after' (never soft-lock)");
				break;
			case BeatType::Approach:
			case BeatType::Interact:
			case BeatType::Deliver:
				if (!P.Has("at")) E.Add("params: 'at' is required");
				break;
			case BeatType::Listen:
				if (!P.Has("at")) E.Add("params: 'at' is required");
				if (Pr.Lines.empty()) E.Add("params: 'lines' is required");
				break;
			case BeatType::Recon:
			case BeatType::Liberate:
			case BeatType::Inspect:
				if (Pr.Points.empty()) E.Add("params: 'points' is required");
				else if (Pr.Need > static_cast<int>(Pr.Points.size())) E.Add("params: 'need' is more than there are points");
				if (B.Type == BeatType::Inspect && !P.Has("restAt")) E.Add("params: 'restAt' is required");
				break;
			case BeatType::Escape:
				if (!P.Has("from")) E.Add("params: 'from' is required (a point or \"start\")");
				if (!P.Has("distance")) E.Add("params: 'distance' is required");
				if (!Pr.FailGoto.empty() && Pr.TimeLimitS <= 0.0) E.Add("params: 'failGoto' needs a 'timeLimit'");
				break;
			case BeatType::Choice:
			{
				if (Pr.Options.empty()) { E.Add("params: 'options' is required"); break; }
				bool bFound = false;
				for (const ChoiceOption& O : Pr.Options) bFound = bFound || O.Id == Pr.DefaultOption;
				if (Pr.DefaultOption.empty()) E.Add("params: 'default' (an option id) is required");
				else if (!bFound) E.Add("params: default '" + Pr.DefaultOption + "' is not one of the options");
				break;
			}
			}
		}

		void ParseHints(const Json& J, Beat& B, Errors& E)
		{
			if (!J.IsArray()) { E.Add("'hints' must be an array"); return; }
			double Prev = -1.0;
			for (size_t i = 0; i < J.Size(); ++i)
			{
				const Json& H = J[i];
				const std::string Where = "hints[" + std::to_string(i) + "]: ";
				if (!H.IsObject()) { E.Add(Where + "must be an object"); continue; }
				const std::string U = FirstUnknown(H, { "after", "sub", "say", "compass", "preciseMarker" });
				if (!U.empty()) { E.Add(Where + "unknown key '" + U + "'"); continue; }
				Hint Out;
				Out.Level = static_cast<int>(i) + 1;
				if (!H["after"].IsNumber() || H["after"].AsNumber() < 0.0) { E.Add(Where + "'after' (seconds >= 0) is required"); continue; }
				Out.AfterS = H["after"].AsNumber();
				if (Out.AfterS < Prev) E.Add(Where + "hints must be in order of 'after'");
				Prev = Out.AfterS;
				if (H.Has("sub") && !H["sub"].IsString()) E.Add(Where + "'sub' must be a string");
				if (H.Has("say") && !H["say"].IsString()) E.Add(Where + "'say' must be a line id");
				if (H.Has("compass") && !H["compass"].IsBool()) E.Add(Where + "'compass' must be true or false");
				if (H.Has("preciseMarker") && !H["preciseMarker"].IsBool()) E.Add(Where + "'preciseMarker' must be true or false");
				Out.Sub = H.Str("sub");
				Out.Say = H.Str("say");
				Out.bCompass = H.Bool("compass");
				Out.bPreciseMarker = H.Bool("preciseMarker");
				if (Out.bCompass && Out.Sub.empty()) Out.Sub = "@hint.compass";
				B.Hints.push_back(std::move(Out));
			}
		}

		void ParseNext(const Json& J, Beat& B, Errors& E)
		{
			if (J.IsString())
			{
				if (J.AsString().empty()) { E.Add("'next' is an empty string"); return; }
				NextRule R;
				R.Goto = J.AsString();
				B.Next.push_back(std::move(R));
				return;
			}
			if (!J.IsArray()) { E.Add("'next' must be a beat id or an array of rules"); return; }
			for (size_t i = 0; i < J.Size(); ++i)
			{
				const Json& Rj = J[i];
				const std::string Where = "next[" + std::to_string(i) + "]: ";
				if (!Rj.IsObject()) { E.Add(Where + "must be an object"); continue; }
				const std::string U = FirstUnknown(Rj, { "if", "goto", "end" });
				if (!U.empty()) { E.Add(Where + "unknown key '" + U + "'"); continue; }
				NextRule R;
				if (Rj.Has("if"))
				{
					std::string Err;
					if (!Cond::FromJson(Rj["if"], R.If, &Err)) { E.Add(Where + "if: " + Err); continue; }
					R.bHasIf = true;
				}
				const bool bGoto = Rj.Has("goto"), bEnd = Rj.Has("end");
				if (bGoto == bEnd) { E.Add(Where + "needs exactly one of 'goto' and 'end'"); continue; }
				if (bGoto)
				{
					if (!Rj["goto"].IsString() || Rj["goto"].AsString().empty()) { E.Add(Where + "'goto' must be a beat id"); continue; }
					R.Goto = Rj["goto"].AsString();
				}
				else
				{
					if (!Rj["end"].IsString()) { E.Add(Where + "'end' must be a string (an ending id, \"auto\" or \"\")"); continue; }
					R.bEnd = true;
					R.Ending = Rj["end"].AsString();
				}
				B.Next.push_back(std::move(R));
			}
		}

		/** Every point a beat mentions (params, actions, conditions), for the "pt:" name check. */
		void CollectPoints(const Beat& B, std::vector<const PointRef*>& Out)
		{
			auto Actions = [&Out](const std::vector<Action>& L)
			{
				for (const Action& A : L)
					if (A.Type == ActionType::Marker || A.Type == ActionType::Teleport || A.Type == ActionType::Cast) Out.push_back(&A.At);
			};
			auto Conds = [&Out](const Cond& C)
			{
				std::vector<const Cond*> Nodes;
				C.Collect(Nodes);
				for (const Cond* N : Nodes)
					if (N->Type == CondType::Near) Out.push_back(&N->At);
			};
			const BeatParams& P = B.Params;
			Out.push_back(&P.At);
			Out.push_back(&P.RestAt);
			Out.push_back(&P.From);
			for (const PointRef& R : P.Points) Out.push_back(&R);
			Actions(P.OnScare);
			Actions(B.Enter);
			Actions(B.Exit);
			Actions(B.Fall.Actions);
			Actions(B.Autoplay);
			if (B.bHasTrigger) Conds(B.Trigger);
			for (const ChoiceOption& O : P.Options) Conds(O.When);
			for (const NextRule& R : B.Next)
				if (R.bHasIf) Conds(R.If);
		}
	}

	// --- names ----------------------------------------------------------------------------------

	const char* ActionTypeName(ActionType Type)
	{
		switch (Type)
		{
		case ActionType::Say: return "say";
		case ActionType::Scene: return "scene";
		case ActionType::Marker: return "marker";
		case ActionType::Unmarker: return "unmarker";
		case ActionType::Flag: return "flag";
		case ActionType::FlagAdd: return "flagAdd";
		case ActionType::Regard: return "regard";
		case ActionType::Sky: return "sky";
		case ActionType::UnlockWeather: return "unlockWeather";
		case ActionType::Toast: return "toast";
		case ActionType::Journal: return "journal";
		case ActionType::Hoard: return "hoard";
		case ActionType::Discover: return "discover";
		case ActionType::Checkpoint: return "checkpoint";
		case ActionType::Teleport: return "teleport";
		case ActionType::Log: return "log";
		case ActionType::Beacon: return "beacon";
		case ActionType::ChartInk: return "chartInk";
		case ActionType::Rest: return "rest";
		case ActionType::Music: return "music";
		case ActionType::Cast: return "cast";
		case ActionType::Uncast: return "uncast";
		case ActionType::Deed: return "deed";
		case ActionType::Sketch: return "sketch";
		case ActionType::Needs: return "needs";
		case ActionType::Perch: return "perch";
		case ActionType::Hunt: return "hunt";
		}
		return "?";
	}

	const char* BeatTypeName(BeatType Type)
	{
		switch (Type)
		{
		case BeatType::Custom: return "custom";
		case BeatType::Search: return "search";
		case BeatType::Approach: return "approach";
		case BeatType::Recon: return "recon";
		case BeatType::Liberate: return "liberate";
		case BeatType::Escape: return "escape";
		case BeatType::Choice: return "choice";
		case BeatType::Interact: return "interact";
		case BeatType::Inspect: return "inspect";
		case BeatType::Deliver: return "deliver";
		case BeatType::Listen: return "listen";
		}
		return "?";
	}

	bool BeatTypeFromName(const std::string& Name, BeatType& Out)
	{
		static const BeatType All[] = { BeatType::Custom, BeatType::Search, BeatType::Approach, BeatType::Recon, BeatType::Liberate, BeatType::Escape,
			BeatType::Choice, BeatType::Interact, BeatType::Inspect, BeatType::Deliver, BeatType::Listen };
		for (BeatType T : All)
			if (Name == BeatTypeName(T)) { Out = T; return true; }
		return false;
	}

	// --- actions --------------------------------------------------------------------------------

	bool Action::IsReplayedOnResume() const
	{
		return Type == ActionType::Marker || Type == ActionType::Unmarker || Type == ActionType::Sky || Type == ActionType::UnlockWeather
			|| Type == ActionType::Beacon || Type == ActionType::Music || Type == ActionType::Cast || Type == ActionType::Uncast
			|| (Type == ActionType::Hunt && (Id == "quiet" || Id == "wake" || Id == "kennel" || Id.compare(0, 6, "reach:") == 0));
	}

	bool Action::ParseList(const Json& J, std::vector<Action>& Out, std::string* OutError)
	{
		if (!J.IsArray()) return SetError(OutError, "actions must be an array of one-key objects");
		for (size_t i = 0; i < J.Size(); ++i)
		{
			const Json& O = J[i];
			const std::string Where = "[" + std::to_string(i) + "] ";
			if (!O.IsObject()) return SetError(OutError, Where + "an action must be an object");
			std::string Key;
			const Json* V = nullptr;
			int N = 0;
			for (size_t k = 0; k < O.Size(); ++k)
			{
				if (IsNote(O.KeyAt(k))) continue;
				Key = O.KeyAt(k);
				V = &O.ValueAt(k);
				++N;
			}
			if (N != 1) return SetError(OutError, Where + "an action object needs exactly one key");
			std::string Err;
			if (!ParseOne(Key, *V, Out, &Err)) return SetError(OutError, Where + Err);
		}
		return true;
	}

	// --- beats and chapters ---------------------------------------------------------------------

	bool ParseBeat(const Json& J, Beat& Out, const std::string& Context, std::vector<std::string>& OutErrors)
	{
		Out = Beat();
		const std::string Ctx = Context.empty() ? std::string() : Context + ": ";
		if (!J.IsObject())
		{
			OutErrors.push_back(Ctx + "a beat must be an object");
			return false;
		}
		Out.Id = J.Str("id");
		Errors E(OutErrors, Ctx + "beat " + (Out.Id.empty() ? std::string("?") : Out.Id) + ": ");
		if (Out.Id.empty()) E.Add("'id' (a string) is required");

		const std::string U = FirstUnknown(J, { "id", "type", "objective", "sub", "directions", "sky", "params", "enter", "trigger",
			"hold", "advance", "hints", "fallback", "exit", "next", "noSave", "incidents", "autoplay", "par" });
		if (!U.empty()) E.Add("unknown key '" + U + "'");

		const std::string TypeName = J.Str("type", "custom");
		if (!BeatTypeFromName(TypeName, Out.Type)) E.Add("unknown type '" + TypeName + "'");

		for (const char* K : { "objective", "sub", "directions" })
			if (J.Has(K) && !J[K].IsString()) E.Add(std::string("'") + K + "' must be a string");
		Out.Objective = J.Str("objective");
		Out.Sub = J.Str("sub");
		Out.Directions = J.Str("directions");

		std::string Err;
		if (J.Has("sky"))
		{
			if (!ParseSky(J["sky"], Out.Sky, &Err)) E.Add(Err);
			else Out.bHasSky = true;
		}

		ParseParams(J["params"], Out, E);

		if (J.Has("enter") && !Action::ParseList(J["enter"], Out.Enter, &Err)) E.Add("enter: " + Err);
		if (J.Has("exit") && !Action::ParseList(J["exit"], Out.Exit, &Err)) E.Add("exit: " + Err);
		if (J.Has("trigger"))
		{
			if (!Cond::FromJson(J["trigger"], Out.Trigger, &Err)) E.Add("trigger: " + Err);
			else Out.bHasTrigger = true;
		}
		if (J.Has("hold"))
		{
			if (!J["hold"].IsNumber() || J["hold"].AsNumber() < 0.0) E.Add("'hold' must be seconds >= 0");
			else Out.HoldS = J["hold"].AsNumber();
		}
		if (J.Has("advance"))
		{
			if (!J["advance"].IsNumber() || J["advance"].AsNumber() < 0.0) E.Add("'advance' must be seconds >= 0");
			else Out.AdvanceS = J["advance"].AsNumber();
		}
		if (J.Has("hints")) ParseHints(J["hints"], Out, E);
		if (J.Has("fallback"))
		{
			const Json& F = J["fallback"];
			const std::string FU = F.IsObject() ? FirstUnknown(F, { "after", "actions", "complete" }) : std::string("?");
			if (!FU.empty()) E.Add(F.IsObject() ? "fallback: unknown key '" + FU + "'" : "'fallback' must be an object");
			else
			{
				if (!F["after"].IsNumber() || F["after"].AsNumber() <= 0.0) E.Add("fallback: 'after' (seconds > 0) is required");
				else Out.Fall.AfterS = F["after"].AsNumber();
				if (F.Has("actions") && !Action::ParseList(F["actions"], Out.Fall.Actions, &Err)) E.Add("fallback: actions: " + Err);
				if (F.Has("complete") && !F["complete"].IsBool()) E.Add("fallback: 'complete' must be true or false");
				Out.Fall.bComplete = F.Bool("complete", true);
			}
		}
		if (J.Has("next")) ParseNext(J["next"], Out, E);
		if (J.Has("noSave"))
		{
			if (!J["noSave"].IsBool()) E.Add("'noSave' must be true or false");
			Out.bNoSave = J.Bool("noSave");
		}
		if (J.Has("incidents"))
		{
			const Json& I = J["incidents"];
			if (!I.IsArray()) E.Add("'incidents' must be an array of ids");
			for (size_t i = 0; i < I.Size(); ++i)
			{
				if (!I[i].IsString()) E.Add("incidents[" + std::to_string(i) + "] must be a string");
				else Out.Incidents.push_back(I[i].AsString());
			}
		}

		if (J.Has("autoplay") && !Action::ParseList(J["autoplay"], Out.Autoplay, &Err)) E.Add("autoplay: " + Err);
		if (J.Has("par"))
		{
			if (!J["par"].IsNumber() || J["par"].AsNumber() < 0.0) E.Add("'par' must be seconds >= 0");
			else Out.ParS = J["par"].AsNumber();
		}

		CheckArchetype(Out, J["params"], E);

		// Held timers: one numbering per beat across every tree the runner evaluates in it.
		int Slots = 0;
		if (Out.bHasTrigger) Slots = AssignSlots(Out.Trigger, Slots);
		for (ChoiceOption& O : Out.Params.Options) Slots = AssignSlots(O.When, Slots);
		for (NextRule& R : Out.Next)
			if (R.bHasIf) Slots = AssignSlots(R.If, Slots);
		Out.NumCondSlots = Slots;
		return E.Ok();
	}

	bool ParseChapter(const Json& J, Chapter& Out, const std::string& Context, std::vector<std::string>& OutErrors)
	{
		Out = Chapter();
		const std::string Ctx = Context.empty() ? std::string() : Context + ": ";
		Errors E(OutErrors, Ctx);
		if (!J.IsObject())
		{
			E.Add("a chapter must be an object");
			return false;
		}
		const std::string U = FirstUnknown(J, { "id", "title", "start", "points", "beats" });
		if (!U.empty()) E.Add("unknown key '" + U + "'");
		Out.Id = J.Str("id");
		Out.Title = J.Str("title");
		Out.Start = J.Str("start");
		if (Out.Id.empty()) E.Add("'id' (a string) is required");
		if (Out.Start.empty()) E.Add("'start' (a beat id) is required");

		const Json& Pts = J["points"];
		if (!Pts.IsNull() && !Pts.IsObject()) E.Add("'points' must be an object of name: [x,y(,z)]");
		for (size_t i = 0; i < Pts.Size(); ++i)
		{
			if (IsNote(Pts.KeyAt(i))) continue;
			PointRef P;
			std::string Err;
			if (!PointRef::FromJson(Pts.ValueAt(i), P, &Err) || !P.bLiteral) E.Add("points: '" + Pts.KeyAt(i) + "' must be [x,y] or [x,y,z] metres");
			else Out.Points[Pts.KeyAt(i)] = P.Literal;
		}

		const Json& Beats = J["beats"];
		if (!Beats.IsArray() || Beats.Size() == 0) E.Add("'beats' must be a non-empty array");
		std::set<std::string> Ids;
		for (size_t i = 0; i < Beats.Size(); ++i)
		{
			Beat B;
			ParseBeat(Beats[i], B, Context, OutErrors);
			if (!B.Id.empty() && !Ids.insert(B.Id).second) E.Add("beat " + B.Id + ": duplicate beat id");
			Out.Beats.push_back(std::move(B));
		}

		if (!Out.Start.empty() && !Ids.count(Out.Start)) E.Add("start '" + Out.Start + "' is not a beat of this chapter");
		for (const Beat& B : Out.Beats)
		{
			const std::string Where = "beat " + B.Id + ": ";
			auto CheckGoto = [&](const std::string& To, const char* What)
			{
				if (!To.empty() && !Ids.count(To)) E.Add(Where + What + " '" + To + "' is not a beat of this chapter");
			};
			for (const NextRule& R : B.Next) CheckGoto(R.Goto, "goto");
			for (const ChoiceOption& O : B.Params.Options) CheckGoto(O.Goto, "option goto");
			CheckGoto(B.Params.FailGoto, "failGoto");

			std::vector<const PointRef*> Refs;
			CollectPoints(B, Refs);
			for (const PointRef* P : Refs)
				if (!P->bLiteral && P->Ref.compare(0, 3, "pt:") == 0 && !Out.Points.count(P->Ref.substr(3)))
					E.Add(Where + "unknown point '" + P->Ref + "' (not in the chapter's \"points\")");
		}
		return E.Ok();
	}

	bool ParseEndings(const Json& J, StoryData& InOut, const std::string& Context, std::vector<std::string>& OutErrors)
	{
		Errors E(OutErrors, Context.empty() ? std::string() : Context + ": ");
		InOut.Endings.clear();
		InOut.DefaultEnding.clear();
		if (!J.IsObject())
		{
			E.Add("endings must be an object");
			return false;
		}
		const std::string U = FirstUnknown(J, { "format", "thresholds", "endings", "default" });
		if (!U.empty()) E.Add("unknown key '" + U + "'");
		if (J.Int("format", 0) != 1) E.Add("'format' must be 1");
		if (J.Has("thresholds"))
		{
			const Json& T = J["thresholds"];
			const std::string TU = T.IsObject() ? FirstUnknown(T, { "kinHigh", "kinMidMin" }) : std::string("?");
			if (!TU.empty()) E.Add("thresholds: must be {kinHigh, kinMidMin}");
			InOut.KinHigh = static_cast<int>(T.Int("kinHigh", InOut.KinHigh));
			InOut.KinMidMin = static_cast<int>(T.Int("kinMidMin", InOut.KinMidMin));
		}
		const Json& L = J["endings"];
		if (!L.IsArray()) E.Add("'endings' must be an array");
		std::set<std::string> Ids;
		for (size_t i = 0; i < L.Size(); ++i)
		{
			const Json& O = L[i];
			const std::string Where = "endings[" + std::to_string(i) + "]: ";
			if (!O.IsObject()) { E.Add(Where + "must be an object"); continue; }
			const std::string OU = FirstUnknown(O, { "id", "title", "when" });
			if (!OU.empty()) E.Add(Where + "unknown key '" + OU + "'");
			Ending End;
			End.Id = O.Str("id");
			End.Title = O.Str("title");
			if (End.Id.empty()) E.Add(Where + "'id' (a string) is required");
			else if (!Ids.insert(End.Id).second) E.Add(Where + "duplicate id '" + End.Id + "'");
			if (O.Has("when"))
			{
				std::string Err;
				if (!Cond::FromJson(O["when"], End.When, &Err)) E.Add(Where + "when: " + Err);
				else
				{
					End.bHasWhen = true;
					End.NumCondSlots = AssignSlots(End.When, 0);
				}
			}
			InOut.Endings.push_back(std::move(End));
		}
		InOut.DefaultEnding = J.Str("default");
		if (InOut.DefaultEnding.empty()) E.Add("'default' (an ending id) is required");
		return E.Ok();
	}

	bool LoadStory(const StoryFileReader& Read, StoryData& Out, std::vector<std::string>& OutErrors)
	{
		Out.Clear();
		const size_t Start = OutErrors.size();
		auto ReadJson = [&](const std::string& Rel, Json& J) -> bool
		{
			std::string Text, Err;
			if (!Read || !Read(Rel, Text)) { OutErrors.push_back(Rel + ": cannot be read"); return false; }
			if (!Json::Parse(Text, J, &Err)) { OutErrors.push_back(Rel + ": " + Err); return false; }
			return true;
		};

		Json S;
		if (!ReadJson("story.json", S)) return false;
		Errors E(OutErrors, "story.json: ");
		if (!S.IsObject()) { E.Add("must be an object"); return false; }
		const std::string U = FirstUnknown(S, { "format", "id", "title", "start", "chapters", "dialogue", "scenes", "endings", "pacing" });
		if (!U.empty()) E.Add("unknown key '" + U + "'");
		if (S.Int("format", 0) != 1) E.Add("'format' must be 1");
		Out.Id = S.Str("id");
		Out.Title = S.Str("title");
		Out.StartChapter = S.Str("start");
		if (Out.StartChapter.empty()) E.Add("'start' (a chapter id) is required");

		std::map<std::string, std::string> ChapterFiles;   // id -> file, so later errors name the file
		const Json& Chs = S["chapters"];
		if (!Chs.IsArray() || Chs.Size() == 0) E.Add("'chapters' must be a non-empty array");
		for (size_t i = 0; i < Chs.Size(); ++i)
		{
			const Json& C = Chs[i];
			const std::string Where = "chapters[" + std::to_string(i) + "]: ";
			if (!C.IsObject()) { E.Add(Where + "must be an object"); continue; }
			const std::string CU = FirstUnknown(C, { "id", "file", "act", "number", "title", "calendar", "next" });
			if (!CU.empty()) E.Add(Where + "unknown key '" + CU + "'");
			const std::string Id = C.Str("id"), File = C.Str("file");
			if (Id.empty() || File.empty()) { E.Add(Where + "'id' and 'file' are required"); continue; }
			if (Out.FindChapter(Id)) { E.Add(Where + "duplicate chapter id '" + Id + "'"); continue; }

			Json CJ;
			if (!ReadJson(File, CJ)) continue;
			Chapter Ch;
			ParseChapter(CJ, Ch, File, OutErrors);
			if (Ch.Id != Id) OutErrors.push_back(File + ": id '" + Ch.Id + "' does not match story.json's '" + Id + "'");
			Ch.Id = Id;
			if (C.Has("title")) Ch.Title = C.Str("title");
			Ch.Act = static_cast<int>(C.Int("act", 0));
			Ch.Number = static_cast<int>(C.Int("number", static_cast<int64_t>(i)));
			Ch.NextChapter = C.Str("next");

			Calendar::ChapterDate D;
			D.ChapterId = Id;
			D.Act = Ch.Act;
			D.Declination = Calendar::DefaultDeclinationForAct(Ch.Act);
			if (C.Has("calendar"))
			{
				const Json& Cal = C["calendar"];
				const std::string KU = Cal.IsObject() ? FirstUnknown(Cal, { "declination", "seasonShift", "startDay", "label" }) : std::string("?");
				if (!KU.empty()) E.Add(Where + "calendar: must be {declination, seasonShift, startDay, label}");
				D.Declination = Cal.Num("declination", D.Declination);
				D.SeasonShift = Cal.Num("seasonShift", 0.0);
				D.StartDay = static_cast<int>(Cal.Int("startDay", 0));
				D.LabelKey = Cal.Str("label");
			}
			Ch.Date = D;
			Out.Calendar.Add(D);
			ChapterFiles[Id] = File;
			Out.Chapters.push_back(std::move(Ch));
		}

		for (const char* K : { "dialogue", "scenes" })
		{
			const Json& L = S[K];
			if (!L.IsNull() && !L.IsArray()) { E.Add(std::string("'") + K + "' must be an array of paths"); continue; }
			for (size_t i = 0; i < L.Size(); ++i)
			{
				if (!L[i].IsString() || L[i].AsString().empty()) { E.Add(std::string(K) + "[" + std::to_string(i) + "] must be a path"); continue; }
				(std::string(K) == "dialogue" ? Out.DialogueFiles : Out.SceneFiles).push_back(L[i].AsString());
			}
		}
		if (S.Has("pacing"))
		{
			Out.CruiseMS = S["pacing"].Num("cruise", Out.CruiseMS);
			Out.FlatOutMS = S["pacing"].Num("flatOut", Out.FlatOutMS);
		}

		const std::string EndingsFile = S.Str("endings");
		if (!EndingsFile.empty())
		{
			Json EJ;
			if (ReadJson(EndingsFile, EJ)) ParseEndings(EJ, Out, EndingsFile, OutErrors);
		}

		// Cross-file references: the start and every chapter's next exist; every named ending exists.
		if (!Out.StartChapter.empty() && !Out.FindChapter(Out.StartChapter)) E.Add("start '" + Out.StartChapter + "' is not a listed chapter");
		std::set<std::string> EndingIds;
		for (const Ending& End : Out.Endings) EndingIds.insert(End.Id);
		if (!Out.DefaultEnding.empty()) EndingIds.insert(Out.DefaultEnding);
		for (const Chapter& Ch : Out.Chapters)
		{
			if (!Ch.NextChapter.empty() && !Out.FindChapter(Ch.NextChapter)) E.Add("chapter " + Ch.Id + ": next '" + Ch.NextChapter + "' is not a listed chapter");
			for (const Beat& B : Ch.Beats)
				for (const NextRule& R : B.Next)
					if (R.bEnd && !R.Ending.empty() && R.Ending != "auto" && !EndingIds.count(R.Ending))
						OutErrors.push_back(ChapterFiles[Ch.Id] + ": beat " + B.Id + ": ending '" + R.Ending + "' is not in " + (EndingsFile.empty() ? std::string("endings (none listed)") : EndingsFile));
		}
		return OutErrors.size() == Start;
	}

	// --- lookups --------------------------------------------------------------------------------

	const Beat* Chapter::FindBeat(const std::string& BeatId) const
	{
		for (const Beat& B : Beats)
			if (B.Id == BeatId) return &B;
		return nullptr;
	}

	int Chapter::BeatIndex(const std::string& BeatId) const
	{
		for (size_t i = 0; i < Beats.size(); ++i)
			if (Beats[i].Id == BeatId) return static_cast<int>(i);
		return -1;
	}

	const Chapter* StoryData::FindChapter(const std::string& ChapterId) const
	{
		for (const Chapter& C : Chapters)
			if (C.Id == ChapterId) return &C;
		return nullptr;
	}

	void StoryData::Clear()
	{
		*this = StoryData();
	}
}
