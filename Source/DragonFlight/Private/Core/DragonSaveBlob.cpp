#include "Core/DragonSaveBlob.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <climits>
#include <utility>

namespace DragonCore
{
	namespace Save
	{
		const char* const KeyWorld = "World";
		const char* const KeyStory = "Story";
		const char* const KeyHunt = "Hunt";
		const char* const KeyAtlas = "Atlas";
		const char* const KeyNeeds = "Needs";

		namespace
		{
			const char* const DumpFormat = "dragonflight.save";

			bool SaveFail(std::string* OutError, const std::string& Msg)
			{
				if (OutError) *OutError = Msg;
				return false;
			}

			std::string SaveWhere(const char* Ctx, const std::string& Key)
			{
				return std::string(Ctx) + "." + Key;
			}

			// --- typed member reads ------------------------------------------------------------
			// A member that is missing (or null) keeps the value already in Out, so an older or
			// hand-trimmed blob loads with defaults; a member of the wrong type is an error, so a
			// typo in a hand-edited dump is reported instead of silently zeroed.

			bool ReadNum(const Json& O, const char* Key, double& Out, const char* Ctx, std::string* OutError)
			{
				const Json& V = O.Get(Key);
				if (V.IsNull()) return true;
				if (!V.IsNumber() || !std::isfinite(V.AsNumber())) return SaveFail(OutError, SaveWhere(Ctx, Key) + " must be a number");
				Out = V.AsNumber();
				return true;
			}

			bool ReadInt64(const Json& O, const char* Key, int64_t& Out, const char* Ctx, std::string* OutError)
			{
				double D = 0.0;
				const Json& V = O.Get(Key);
				if (V.IsNull()) return true;
				if (!ReadNum(O, Key, D, Ctx, OutError)) return false;
				// 2^62: well past any day count or unix time, and far from int64 overflow on the cast
				if (std::fabs(D) > 4.6e18) return SaveFail(OutError, SaveWhere(Ctx, Key) + " is out of range");
				Out = V.AsInt();
				return true;
			}

			bool ReadInt(const Json& O, const char* Key, int& Out, const char* Ctx, std::string* OutError)
			{
				int64_t L = Out;
				if (!ReadInt64(O, Key, L, Ctx, OutError)) return false;
				if (L < INT_MIN || L > INT_MAX) return SaveFail(OutError, SaveWhere(Ctx, Key) + " is out of range");
				Out = static_cast<int>(L);
				return true;
			}

			bool ReadBool(const Json& O, const char* Key, bool& Out, const char* Ctx, std::string* OutError)
			{
				const Json& V = O.Get(Key);
				if (V.IsNull()) return true;
				if (!V.IsBool()) return SaveFail(OutError, SaveWhere(Ctx, Key) + " must be true or false");
				Out = V.AsBool();
				return true;
			}

			bool ReadStr(const Json& O, const char* Key, std::string& Out, const char* Ctx, std::string* OutError)
			{
				const Json& V = O.Get(Key);
				if (V.IsNull()) return true;
				if (!V.IsString()) return SaveFail(OutError, SaveWhere(Ctx, Key) + " must be a string");
				Out = V.AsString();
				return true;
			}

			/** OutObj: the member when it is an object, nullptr when missing. */
			bool ReadObj(const Json& O, const char* Key, const Json*& OutObj, const char* Ctx, std::string* OutError)
			{
				OutObj = nullptr;
				const Json& V = O.Get(Key);
				if (V.IsNull()) return true;
				if (!V.IsObject()) return SaveFail(OutError, SaveWhere(Ctx, Key) + " must be an object");
				OutObj = &V;
				return true;
			}

			template <typename AddFn>
			bool ReadStrArray(const Json& O, const char* Key, const char* Ctx, std::string* OutError, AddFn Add)
			{
				const Json& V = O.Get(Key);
				if (V.IsNull()) return true;
				if (!V.IsArray()) return SaveFail(OutError, SaveWhere(Ctx, Key) + " must be an array of strings");
				for (size_t i = 0; i < V.Size(); ++i)
				{
					if (!V[i].IsString()) return SaveFail(OutError, SaveWhere(Ctx, Key) + " must be an array of strings");
					Add(V[i].AsString());
				}
				return true;
			}

			bool ReadStrSet(const Json& O, const char* Key, std::set<std::string>& Out, const char* Ctx, std::string* OutError)
			{
				std::set<std::string> S;
				if (!ReadStrArray(O, Key, Ctx, OutError, [&S](const std::string& V) { S.insert(V); })) return false;
				if (O.Has(Key)) Out = std::move(S);
				return true;
			}

			bool ReadStrList(const Json& O, const char* Key, std::vector<std::string>& Out, const char* Ctx, std::string* OutError)
			{
				std::vector<std::string> L;
				if (!ReadStrArray(O, Key, Ctx, OutError, [&L](const std::string& V) { L.push_back(V); })) return false;
				if (O.Has(Key)) Out = std::move(L);
				return true;
			}

			// --- writes ---------------------------------------------------------------------

			template <typename Container>
			Json StrArray(const Container& C)
			{
				Json A = Json::MakeArray();
				for (const std::string& S : C) A.Push(Json(S));
				return A;
			}

			// --- World version 0 -> 1 ----------------------------------------------------------

			/**
			 * v0 (SYS_Tech §5's first proposal) kept the dragon, the sky and per-settlement
			 * "trust" in three loose groups. The step reads them into a v1 WorldStateData and
			 * writes that out whole, so a migrated blob has exactly the members a fresh v1 save
			 * would have. Health and shots are dropped: M2 replaces them with the Needs blob.
			 */
			bool MigrateWorld0To1(Json& InOut, std::string* OutError)
			{
				if (!InOut.IsObject()) return SaveFail(OutError, "World v0: not an object");
				WorldStateData W;

				const Json* Dragon = nullptr;
				if (!ReadObj(InOut, "dragon", Dragon, "World v0", OutError)) return false;
				if (Dragon)
				{
					W.bHasPose = true;
					if (!ReadNum(*Dragon, "x", W.Pose.PosM.X, "World v0.dragon", OutError)) return false;
					if (!ReadNum(*Dragon, "y", W.Pose.PosM.Y, "World v0.dragon", OutError)) return false;
					if (!ReadNum(*Dragon, "z", W.Pose.PosM.Z, "World v0.dragon", OutError)) return false;
					if (!ReadNum(*Dragon, "yaw", W.Pose.YawDeg, "World v0.dragon", OutError)) return false;
					if (!ReadBool(*Dragon, "grounded", W.Pose.bGrounded, "World v0.dragon", OutError)) return false;
				}

				const Json* Sky = nullptr;
				if (!ReadObj(InOut, "sky", Sky, "World v0", OutError)) return false;
				if (Sky)
				{
					if (!ReadNum(*Sky, "hours", W.Hours, "World v0.sky", OutError)) return false;
					if (!ReadInt64(*Sky, "days", W.Day, "World v0.sky", OutError)) return false;
					if (!ReadInt(*Sky, "weather", W.Weather, "World v0.sky", OutError)) return false;
					if (!ReadBool(*Sky, "auto", W.bAutoWeather, "World v0.sky", OutError)) return false;
				}

				const Json* Trust = nullptr;
				if (!ReadObj(InOut, "trust", Trust, "World v0", OutError)) return false;
				if (Trust)
				{
					for (size_t i = 0; i < Trust->Size(); ++i)
					{
						const std::string& Place = Trust->KeyAt(i);
						const Json& V = Trust->ValueAt(i);
						if (!V.IsNumber()) return SaveFail(OutError, "World v0.trust." + Place + " must be a number");
						const int Index = SettlementIndex(Place);
						if (Index < 0) continue;   // never a canonical settlement: nothing to carry
						RegardEntry E;
						E.Value = V.AsNumber();
						// v0 kept no history; whatever good standing there was counts as kindness done
						E.PositiveSum = E.Value > 0.0 ? E.Value : 0.0;
						W.Regard.SetEntry(Index, E);
					}
				}

				InOut = W.ToJson();
				return true;
			}

			using StepTable = std::map<std::pair<std::string, int>, MigrateStep>;

			/**
			 * Function-local so static registrars in other .cpp files can add steps during static
			 * initialisation in any order; the built-in steps are in it from first use.
			 */
			StepTable& MigrationSteps()
			{
				static StepTable Table = []()
				{
					StepTable T;
					T[std::make_pair(std::string("World"), 0)] = &MigrateWorld0To1;
					return T;
				}();
				return Table;
			}
		}

		const std::vector<std::string>& AllKeys()
		{
			static const std::vector<std::string> Keys = { KeyWorld, KeyStory, KeyHunt, KeyAtlas, KeyNeeds };
			return Keys;
		}

		int CurrentVersion(const std::string& Key)
		{
			for (const std::string& K : AllKeys())
				if (K == Key) return 1;
			return 0;
		}

		// --- slots -----------------------------------------------------------------------------

		int RingSize(SlotKind Kind)
		{
			switch (Kind)
			{
			case SlotKind::Auto: return 3;
			case SlotKind::Rest: return 5;
			case SlotKind::Manual: return 5;
			}
			return 0;
		}

		const char* KindName(SlotKind Kind)
		{
			switch (Kind)
			{
			case SlotKind::Auto: return "auto";
			case SlotKind::Rest: return "rest";
			case SlotKind::Manual: return "manual";
			}
			return "auto";
		}

		bool KindFromName(const std::string& Name, SlotKind& Out)
		{
			const SlotKind All[] = { SlotKind::Auto, SlotKind::Rest, SlotKind::Manual };
			for (SlotKind K : All)
			{
				if (Name == KindName(K))
				{
					Out = K;
					return true;
				}
			}
			return false;
		}

		bool IsValidSaga(int Saga)
		{
			return (Saga >= 1 && Saga <= MaxSaga) || Saga == TestSaga;
		}

		std::string SlotName(int Saga, SlotKind Kind, int Index)
		{
			// "" for anything out of range: a bad slot must never alias a real one
			if (!IsValidSaga(Saga) || Index < 0 || Index >= RingSize(Kind)) return std::string();
			char Buf[48];
			std::snprintf(Buf, sizeof(Buf), "saga%d_%s%d", Saga, KindName(Kind), Index);
			return Buf;
		}

		bool ParseSlotName(const std::string& Name, int& OutSaga, SlotKind& OutKind, int& OutIndex)
		{
			if (Name.compare(0, 4, "saga") != 0) return false;
			size_t Pos = 4;
			const size_t SagaStart = Pos;
			while (Pos < Name.size() && Name[Pos] >= '0' && Name[Pos] <= '9' && Pos - SagaStart < 3) ++Pos;
			if (Pos == SagaStart || Pos >= Name.size() || Name[Pos] != '_') return false;
			const int Saga = static_cast<int>(std::strtol(Name.c_str() + SagaStart, nullptr, 10));
			++Pos;

			const size_t KindStart = Pos;
			while (Pos < Name.size() && Name[Pos] >= 'a' && Name[Pos] <= 'z') ++Pos;
			SlotKind Kind = SlotKind::Auto;
			if (!KindFromName(Name.substr(KindStart, Pos - KindStart), Kind)) return false;

			const size_t IndexStart = Pos;
			while (Pos < Name.size() && Name[Pos] >= '0' && Name[Pos] <= '9' && Pos - IndexStart < 3) ++Pos;
			if (Pos == IndexStart || Pos != Name.size()) return false;
			const int Index = static_cast<int>(std::strtol(Name.c_str() + IndexStart, nullptr, 10));

			// Round-trip through SlotName: rejects out-of-range values and spellings such as
			// "saga01_auto0" that would otherwise name the same slot twice.
			if (SlotName(Saga, Kind, Index) != Name) return false;
			OutSaga = Saga;
			OutKind = Kind;
			OutIndex = Index;
			return true;
		}

		int NextRingIndex(const std::vector<int64_t>& Stamps)
		{
			int Oldest = 0;
			for (size_t i = 0; i < Stamps.size(); ++i)
			{
				if (Stamps[i] == 0) return static_cast<int>(i);
				if (Stamps[i] < Stamps[static_cast<size_t>(Oldest)]) Oldest = static_cast<int>(i);   // strict: ties keep the lower index
			}
			return Oldest;
		}

		// --- World -----------------------------------------------------------------------------

		Json WorldStateData::ToJson() const
		{
			Json J = Json::MakeObject();

			Json Clock = Json::MakeObject();
			Clock.Set("day", Json(Day)).Set("hours", Json(Hours)).Set("playtimeS", Json(PlaytimeS));
			// Only when set (a beat's sky "hold"), so the usual blob reads exactly as IMPL §4.3 shows it.
			if (bClockHeld) Clock.Set("held", Json(true));
			J.Set("clock", std::move(Clock));

			Json Wx = Json::MakeObject();
			Wx.Set("preset", Json(Weather)).Set("auto", Json(bAutoWeather)).Set("lock", Json(WeatherLock));
			J.Set("weather", std::move(Wx));

			Json Cal = Json::MakeObject();
			Cal.Set("chapter", Json(ChapterId)).Set("seasonShift", Json(SeasonShift));
			J.Set("calendar", std::move(Cal));

			// all twelve, canonical order: a dump reads the same for every save, and a diff of
			// two dumps lines up settlement by settlement
			Json Reg = Json::MakeObject();
			for (int i = 0; i < NumSettlements; ++i)
			{
				const RegardEntry& E = Regard.Entry(i);
				Json R = Json::MakeObject();
				R.Set("v", Json(E.Value)).Set("pos", Json(E.PositiveSum));
				Reg.Set(SettlementIds[i], std::move(R));
			}
			J.Set("regard", std::move(Reg));

			Json F = Json::MakeObject();
			for (const auto& KV : Flags) F.Set(KV.first, Json(KV.second));
			J.Set("flags", std::move(F));

			J.Set("hoard", StrArray(Hoard));             // std::set: already sorted
			J.Set("discovered", StrArray(Discovered));

			if (bHasPose)
			{
				Json P = Json::MakeObject();
				Json Pos = Json::MakeArray();
				Pos.Push(Json(Pose.PosM.X)).Push(Json(Pose.PosM.Y)).Push(Json(Pose.PosM.Z));
				P.Set("posM", std::move(Pos)).Set("yawDeg", Json(Pose.YawDeg)).Set("grounded", Json(Pose.bGrounded)).Set("swimming", Json(Pose.bSwimming));
				J.Set("pose", std::move(P));
			}
			return J;
		}

		bool WorldStateData::FromJson(const Json& J, WorldStateData& Out, std::string* OutError)
		{
			if (!J.IsObject()) return SaveFail(OutError, "World: not an object");
			// Read into a fresh value: on any error Out is left exactly as it was.
			WorldStateData W;

			const Json* Clock = nullptr;
			if (!ReadObj(J, "clock", Clock, "World", OutError)) return false;
			if (Clock)
			{
				if (!ReadInt64(*Clock, "day", W.Day, "World.clock", OutError)) return false;
				if (!ReadNum(*Clock, "hours", W.Hours, "World.clock", OutError)) return false;
				if (!ReadNum(*Clock, "playtimeS", W.PlaytimeS, "World.clock", OutError)) return false;
				if (!ReadBool(*Clock, "held", W.bClockHeld, "World.clock", OutError)) return false;
			}

			const Json* Wx = nullptr;
			if (!ReadObj(J, "weather", Wx, "World", OutError)) return false;
			if (Wx)
			{
				if (!ReadInt(*Wx, "preset", W.Weather, "World.weather", OutError)) return false;
				if (!ReadBool(*Wx, "auto", W.bAutoWeather, "World.weather", OutError)) return false;
				if (!ReadInt(*Wx, "lock", W.WeatherLock, "World.weather", OutError)) return false;
			}

			const Json* Cal = nullptr;
			if (!ReadObj(J, "calendar", Cal, "World", OutError)) return false;
			if (Cal)
			{
				if (!ReadStr(*Cal, "chapter", W.ChapterId, "World.calendar", OutError)) return false;
				if (!ReadNum(*Cal, "seasonShift", W.SeasonShift, "World.calendar", OutError)) return false;
			}

			const Json* Reg = nullptr;
			if (!ReadObj(J, "regard", Reg, "World", OutError)) return false;
			if (Reg)
			{
				for (size_t i = 0; i < Reg->Size(); ++i)
				{
					const std::string& Place = Reg->KeyAt(i);
					const Json& V = Reg->ValueAt(i);
					const std::string Ctx = "World.regard." + Place;
					if (!V.IsObject()) return SaveFail(OutError, Ctx + " must be an object");
					const int Index = SettlementIndex(Place);
					if (Index < 0) continue;   // unknown place: ignored like any unknown member
					RegardEntry E = W.Regard.Entry(Index);
					if (!ReadNum(V, "v", E.Value, Ctx.c_str(), OutError)) return false;
					if (!ReadNum(V, "pos", E.PositiveSum, Ctx.c_str(), OutError)) return false;
					W.Regard.SetEntry(Index, E);
				}
			}

			const Json* F = nullptr;
			if (!ReadObj(J, "flags", F, "World", OutError)) return false;
			if (F)
			{
				for (size_t i = 0; i < F->Size(); ++i)
				{
					int V = 0;
					if (!ReadInt(*F, F->KeyAt(i).c_str(), V, "World.flags", OutError)) return false;
					W.Flags[F->KeyAt(i)] = V;
				}
			}

			if (!ReadStrSet(J, "hoard", W.Hoard, "World", OutError)) return false;
			if (!ReadStrSet(J, "discovered", W.Discovered, "World", OutError)) return false;

			const Json* P = nullptr;
			if (!ReadObj(J, "pose", P, "World", OutError)) return false;
			if (P)
			{
				W.bHasPose = true;
				const Json& Pos = P->Get("posM");
				if (!Pos.IsNull())
				{
					if (!Pos.IsArray() || Pos.Size() != 3 || !Pos[0].IsNumber() || !Pos[1].IsNumber() || !Pos[2].IsNumber())
						return SaveFail(OutError, "World.pose.posM must be [x, y, z]");
					W.Pose.PosM = Vec3(Pos[0].AsNumber(), Pos[1].AsNumber(), Pos[2].AsNumber());
				}
				if (!ReadNum(*P, "yawDeg", W.Pose.YawDeg, "World.pose", OutError)) return false;
				if (!ReadBool(*P, "grounded", W.Pose.bGrounded, "World.pose", OutError)) return false;
				if (!ReadBool(*P, "swimming", W.Pose.bSwimming, "World.pose", OutError)) return false;
			}

			Out = std::move(W);
			return true;
		}

		bool WorldStateData::operator==(const WorldStateData& O) const
		{
			// The pose is only part of the state when there is one: it is not written otherwise,
			// so a stale Pose behind bHasPose == false must not make a round trip unequal.
			if (bHasPose != O.bHasPose) return false;
			if (bHasPose && !(Pose == O.Pose)) return false;
			return Day == O.Day && Hours == O.Hours && PlaytimeS == O.PlaytimeS && bClockHeld == O.bClockHeld
				&& Weather == O.Weather && bAutoWeather == O.bAutoWeather && WeatherLock == O.WeatherLock
				&& ChapterId == O.ChapterId && SeasonShift == O.SeasonShift
				&& Regard == O.Regard && Flags == O.Flags && Hoard == O.Hoard && Discovered == O.Discovered;
		}

		// --- Story -----------------------------------------------------------------------------

		Json StoryStateData::ToJson() const
		{
			Json J = Json::MakeObject();
			J.Set("active", Json(bActive));
			J.Set("chapter", Json(ChapterId));
			J.Set("beat", Json(BeatId));
			J.Set("beatTimeS", Json(BeatTimeS));
			J.Set("local", BeatLocal);
			J.Set("visited", StrArray(Visited));
			Json C = Json::MakeObject();
			for (const auto& KV : Choices) C.Set(KV.first, Json(KV.second));
			J.Set("choices", std::move(C));
			J.Set("said", StrArray(Said));
			J.Set("scenesSeen", StrArray(ScenesSeen));
			J.Set("journal", StrArray(Journal));
			J.Set("complete", Json(bComplete));
			J.Set("ending", Json(EndingId));
			return J;
		}

		bool StoryStateData::FromJson(const Json& J, StoryStateData& Out, std::string* OutError)
		{
			if (!J.IsObject()) return SaveFail(OutError, "Story: not an object");
			StoryStateData S;
			if (!ReadBool(J, "active", S.bActive, "Story", OutError)) return false;
			if (!ReadStr(J, "chapter", S.ChapterId, "Story", OutError)) return false;
			if (!ReadStr(J, "beat", S.BeatId, "Story", OutError)) return false;
			if (!ReadNum(J, "beatTimeS", S.BeatTimeS, "Story", OutError)) return false;

			const Json& Local = J.Get("local");
			if (!Local.IsNull() && !Local.IsObject()) return SaveFail(OutError, "Story.local must be an object or null");
			S.BeatLocal = Local;

			if (!ReadStrList(J, "visited", S.Visited, "Story", OutError)) return false;

			const Json* C = nullptr;
			if (!ReadObj(J, "choices", C, "Story", OutError)) return false;
			if (C)
			{
				for (size_t i = 0; i < C->Size(); ++i)
				{
					std::string V;
					if (!ReadStr(*C, C->KeyAt(i).c_str(), V, "Story.choices", OutError)) return false;
					S.Choices[C->KeyAt(i)] = V;
				}
			}

			if (!ReadStrSet(J, "said", S.Said, "Story", OutError)) return false;
			if (!ReadStrSet(J, "scenesSeen", S.ScenesSeen, "Story", OutError)) return false;
			if (!ReadStrSet(J, "journal", S.Journal, "Story", OutError)) return false;
			if (!ReadBool(J, "complete", S.bComplete, "Story", OutError)) return false;
			if (!ReadStr(J, "ending", S.EndingId, "Story", OutError)) return false;

			Out = std::move(S);
			return true;
		}

		bool StoryStateData::operator==(const StoryStateData& O) const
		{
			return bActive == O.bActive && ChapterId == O.ChapterId && BeatId == O.BeatId && BeatTimeS == O.BeatTimeS
				&& BeatLocal == O.BeatLocal && Visited == O.Visited && Choices == O.Choices && Said == O.Said
				&& ScenesSeen == O.ScenesSeen && Journal == O.Journal && bComplete == O.bComplete && EndingId == O.EndingId;
		}

		// --- Header ----------------------------------------------------------------------------

		Json HeaderData::ToJson() const
		{
			Json J = Json::MakeObject();
			J.Set("saga", Json(Saga));
			J.Set("kind", Json(Kind));
			J.Set("index", Json(Index));
			J.Set("reason", Json(Reason));
			J.Set("label", Json(Label));
			J.Set("chapter", Json(ChapterId));
			J.Set("beat", Json(BeatId));
			J.Set("chapterTitle", Json(ChapterTitle));
			J.Set("region", Json(RegionId));
			J.Set("day", Json(Day));
			J.Set("hours", Json(Hours));
			J.Set("playtimeS", Json(PlaytimeS));
			J.Set("unixTime", Json(UnixTime));
			J.Set("difficulty", Json(Difficulty));
			J.Set("completionPct", Json(CompletionPct));
			J.Set("buildId", Json(BuildId));
			J.Set("fileVersion", Json(SavedFileVersion));
			return J;
		}

		bool HeaderData::FromJson(const Json& J, HeaderData& Out, std::string* OutError)
		{
			if (!J.IsObject()) return SaveFail(OutError, "header: not an object");
			HeaderData H;
			if (!ReadInt(J, "saga", H.Saga, "header", OutError)) return false;
			if (!ReadStr(J, "kind", H.Kind, "header", OutError)) return false;
			SlotKind K = SlotKind::Auto;
			if (!KindFromName(H.Kind, K)) return SaveFail(OutError, "header.kind must be auto, rest or manual (got '" + H.Kind + "')");
			if (!ReadInt(J, "index", H.Index, "header", OutError)) return false;
			if (!ReadStr(J, "reason", H.Reason, "header", OutError)) return false;
			if (!ReadStr(J, "label", H.Label, "header", OutError)) return false;
			if (!ReadStr(J, "chapter", H.ChapterId, "header", OutError)) return false;
			if (!ReadStr(J, "beat", H.BeatId, "header", OutError)) return false;
			if (!ReadStr(J, "chapterTitle", H.ChapterTitle, "header", OutError)) return false;
			if (!ReadStr(J, "region", H.RegionId, "header", OutError)) return false;
			if (!ReadInt64(J, "day", H.Day, "header", OutError)) return false;
			if (!ReadNum(J, "hours", H.Hours, "header", OutError)) return false;
			if (!ReadNum(J, "playtimeS", H.PlaytimeS, "header", OutError)) return false;
			if (!ReadInt64(J, "unixTime", H.UnixTime, "header", OutError)) return false;
			if (!ReadStr(J, "difficulty", H.Difficulty, "header", OutError)) return false;
			if (!ReadNum(J, "completionPct", H.CompletionPct, "header", OutError)) return false;
			if (!ReadStr(J, "buildId", H.BuildId, "header", OutError)) return false;
			if (!ReadInt(J, "fileVersion", H.SavedFileVersion, "header", OutError)) return false;
			Out = std::move(H);
			return true;
		}

		bool HeaderData::operator==(const HeaderData& O) const
		{
			return Saga == O.Saga && Kind == O.Kind && Index == O.Index && Reason == O.Reason && Label == O.Label
				&& ChapterId == O.ChapterId && BeatId == O.BeatId && ChapterTitle == O.ChapterTitle && RegionId == O.RegionId
				&& Day == O.Day && Hours == O.Hours && PlaytimeS == O.PlaytimeS && UnixTime == O.UnixTime
				&& Difficulty == O.Difficulty && CompletionPct == O.CompletionPct && BuildId == O.BuildId
				&& SavedFileVersion == O.SavedFileVersion;
		}

		// --- migration -------------------------------------------------------------------------

		bool RegisterMigration(const std::string& Key, int FromVersion, MigrateStep Step)
		{
			if (Key.empty() || FromVersion < 0 || !Step) return false;
			return MigrationSteps().emplace(std::make_pair(Key, FromVersion), Step).second;
		}

		bool Upgrade(const std::string& Key, int& InOutVersion, Json& InOut, std::string* OutError)
		{
			const int Current = CurrentVersion(Key);
			char Buf[160];
			if (InOutVersion < 0)
			{
				std::snprintf(Buf, sizeof(Buf), "%s blob has a bad version (%d)", Key.c_str(), InOutVersion);
				return SaveFail(OutError, Buf);
			}
			if (InOutVersion > Current)
			{
				// A save from a later build: its meaning is unknown here, so refuse rather than
				// load it half-understood and overwrite it with less on the next save.
				std::snprintf(Buf, sizeof(Buf), "%s blob is version %d, this build reads up to %d (saved by a newer build)", Key.c_str(), InOutVersion, Current);
				return SaveFail(OutError, Buf);
			}
			const StepTable& Table = MigrationSteps();
			while (InOutVersion < Current)
			{
				const auto It = Table.find(std::make_pair(Key, InOutVersion));
				if (It == Table.end())
				{
					std::snprintf(Buf, sizeof(Buf), "%s blob: no migration from version %d to %d", Key.c_str(), InOutVersion, InOutVersion + 1);
					return SaveFail(OutError, Buf);
				}
				std::string StepError;
				if (!It->second(InOut, &StepError))
				{
					std::snprintf(Buf, sizeof(Buf), "%s blob: migration %d->%d failed: ", Key.c_str(), InOutVersion, InOutVersion + 1);
					return SaveFail(OutError, Buf + StepError);
				}
				++InOutVersion;
			}
			return true;
		}

		Json WorldV0Example()
		{
			Json Dragon = Json::MakeObject();
			Dragon.Set("x", Json(120.5)).Set("y", Json(-5300.25)).Set("z", Json(64.0)).Set("yaw", Json(90.0))
				.Set("grounded", Json(true)).Set("health", Json(80)).Set("shots", Json(4));
			Json Sky = Json::MakeObject();
			Sky.Set("hours", Json(7.25)).Set("days", Json(3)).Set("weather", Json(5)).Set("auto", Json(false));
			Json Trust = Json::MakeObject();
			Trust.Set("place_vardvik", Json(12.5)).Set("place_hagey", Json(-30));
			Json J = Json::MakeObject();
			J.Set("dragon", std::move(Dragon)).Set("sky", std::move(Sky)).Set("trust", std::move(Trust));
			return J;
		}

		WorldStateData WorldV0ExampleExpected()
		{
			// Built by hand (not by running the step) so the migration test compares against an
			// independent statement of the rules in IMPL §4.3.
			WorldStateData W;
			W.Day = 3;
			W.Hours = 7.25;
			W.PlaytimeS = 0.0;
			W.Weather = 5;
			W.bAutoWeather = false;
			W.WeatherLock = -1;
			RegardEntry Vardvik;
			Vardvik.Value = 12.5;
			Vardvik.PositiveSum = 12.5;
			W.Regard.SetEntry(SettlementIndex("place_vardvik"), Vardvik);
			RegardEntry Hagey;
			Hagey.Value = -30.0;
			Hagey.PositiveSum = 0.0;
			W.Regard.SetEntry(SettlementIndex("place_hagey"), Hagey);
			W.bHasPose = true;
			W.Pose.PosM = Vec3(120.5, -5300.25, 64.0);
			W.Pose.YawDeg = 90.0;
			W.Pose.bGrounded = true;
			W.Pose.bSwimming = false;
			return W;
		}

		// --- dumps -----------------------------------------------------------------------------

		std::string WriteDump(const DumpData& In, bool bPretty)
		{
			Json J = Json::MakeObject();
			J.Set("format", Json(DumpFormat));
			J.Set("fileVersion", Json(FileVersion));
			J.Set("header", In.Header.ToJson());

			// Known keys first in AllKeys() order (a person reads World, then Story), then any
			// others a later build added, so nothing is dropped.
			std::vector<std::string> Order;
			for (const std::string& K : AllKeys())
				if (In.Blobs.count(K)) Order.push_back(K);
			for (const auto& KV : In.Blobs)
				if (CurrentVersion(KV.first) == 0) Order.push_back(KV.first);

			Json Blobs = Json::MakeObject();
			for (const std::string& K : Order)
			{
				const BlobText& B = In.Blobs.at(K);
				Json Entry = Json::MakeObject();
				Entry.Set("v", Json(B.Version));
				Json Data;
				if (Json::Parse(B.JsonText, Data))
				{
					Entry.Set("data", std::move(Data));
				}
				else
				{
					// Not JSON (a damaged blob): keep its text verbatim so the dump still holds
					// everything the save did, and ReadDump gives the same bytes back.
					Entry.Set("text", Json(B.JsonText));
				}
				Blobs.Set(K, std::move(Entry));
			}
			J.Set("blobs", std::move(Blobs));
			return J.Dump(bPretty ? 2 : -1);
		}

		bool ReadDump(const std::string& Utf8, DumpData& Out, std::string* OutError)
		{
			Json J;
			std::string ParseError;
			if (!Json::Parse(Utf8, J, &ParseError)) return SaveFail(OutError, "dump: " + ParseError);
			if (!J.IsObject()) return SaveFail(OutError, "dump: not an object");
			if (J.Str("format") != DumpFormat) return SaveFail(OutError, std::string("dump: \"format\" must be \"") + DumpFormat + "\"");

			int Version = FileVersion;
			if (!ReadInt(J, "fileVersion", Version, "dump", OutError)) return false;
			if (Version > FileVersion)
			{
				char Buf[96];
				std::snprintf(Buf, sizeof(Buf), "dump: file version %d, this build reads up to %d", Version, FileVersion);
				return SaveFail(OutError, Buf);
			}

			DumpData D;
			const Json* H = nullptr;
			if (!ReadObj(J, "header", H, "dump", OutError)) return false;
			if (H && !HeaderData::FromJson(*H, D.Header, OutError)) return false;

			const Json* Blobs = nullptr;
			if (!ReadObj(J, "blobs", Blobs, "dump", OutError)) return false;
			if (Blobs)
			{
				for (size_t i = 0; i < Blobs->Size(); ++i)
				{
					const std::string& K = Blobs->KeyAt(i);
					const Json& E = Blobs->ValueAt(i);
					const std::string Ctx = "dump.blobs." + K;
					if (!E.IsObject()) return SaveFail(OutError, Ctx + " must be an object");
					BlobText B;
					if (!E.Has("v")) return SaveFail(OutError, Ctx + ".v is missing");
					if (!ReadInt(E, "v", B.Version, Ctx.c_str(), OutError)) return false;
					if (E.Has("data"))
					{
						B.JsonText = E.Get("data").Dump();
					}
					else
					{
						if (!E.Get("text").IsString()) return SaveFail(OutError, Ctx + " needs \"data\"");
						B.JsonText = E.Get("text").AsString();
					}
					D.Blobs[K] = std::move(B);
				}
			}
			Out = std::move(D);
			return true;
		}
	}
}
