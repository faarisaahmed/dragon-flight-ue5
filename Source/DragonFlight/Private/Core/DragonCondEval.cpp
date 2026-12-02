#include "Core/DragonCondEval.h"

#include "Core/DragonCalendar.h"
#include "Core/DragonSaveBlob.h"

#include <algorithm>
#include <initializer_list>
#include <utility>

namespace DragonCore
{
	namespace
	{
		/** Every loader ignores "_note" (IMPL §5.1): data authors leave themselves comments there. */
		bool IsNote(const std::string& Key) { return Key == "_note"; }

		bool SetError(std::string* OutError, const std::string& Msg)
		{
			if (OutError) *OutError = Msg;
			return false;
		}

		const char* const CompareKeys[] = { "eq", "ne", "ge", "le", "gt", "lt" };
		const CompareOp CompareOps[] = { CompareOp::Eq, CompareOp::Ne, CompareOp::Ge, CompareOp::Le, CompareOp::Gt, CompareOp::Lt };

		bool CompareFromKey(const std::string& Key, CompareOp& Out)
		{
			for (int i = 0; i < 6; ++i)
				if (Key == CompareKeys[i]) { Out = CompareOps[i]; return true; }
			return false;
		}

		const char* CompareKey(CompareOp Op)
		{
			for (int i = 0; i < 6; ++i)
				if (CompareOps[i] == Op) return CompareKeys[i];
			return "ge";
		}

		/**
		 * Reads the one comparison member of Obj ("ge": 9). Members named in Allowed are left for the
		 * caller; anything else is an unknown key. Exactly one comparison is required, so
		 * {"ge":1,"le":5} is an error rather than a silent "the last one wins".
		 */
		bool ParseComparison(const Json& Obj, const char* What, const std::vector<std::string>& Allowed, CompareOp& OutOp, double& OutValue, std::string* OutError)
		{
			int Found = 0;
			for (size_t i = 0; i < Obj.Size(); ++i)
			{
				const std::string& K = Obj.KeyAt(i);
				if (IsNote(K) || std::find(Allowed.begin(), Allowed.end(), K) != Allowed.end()) continue;
				CompareOp Op;
				if (!CompareFromKey(K, Op)) return SetError(OutError, std::string(What) + ": unknown key '" + K + "'");
				if (!Obj.ValueAt(i).IsNumber()) return SetError(OutError, std::string(What) + ": '" + K + "' must be a number");
				OutOp = Op;
				OutValue = Obj.ValueAt(i).AsNumber();
				++Found;
			}
			if (Found != 1) return SetError(OutError, std::string(What) + ": needs exactly one of eq, ne, ge, le, gt, lt");
			return true;
		}

		/** The one meaningful key of a condition object (skipping "_note"); empty when there is not exactly one. */
		bool SingleKey(const Json& J, std::string& OutKey, const Json*& OutValue)
		{
			int N = 0;
			for (size_t i = 0; i < J.Size(); ++i)
			{
				if (IsNote(J.KeyAt(i))) continue;
				OutKey = J.KeyAt(i);
				OutValue = &J.ValueAt(i);
				++N;
			}
			return N == 1;
		}

		bool CheckKeys(const Json& Obj, const char* What, std::initializer_list<const char*> Known, std::string* OutError)
		{
			for (size_t i = 0; i < Obj.Size(); ++i)
			{
				const std::string& K = Obj.KeyAt(i);
				if (IsNote(K)) continue;
				bool bOk = false;
				for (const char* N : Known)
					if (K == N) { bOk = true; break; }
				if (!bOk) return SetError(OutError, std::string(What) + ": unknown key '" + K + "'");
			}
			return true;
		}

		bool ReadNumber(const Json& Obj, const char* What, const char* Key, bool bRequired, double& Out, std::string* OutError)
		{
			const Json* V = Obj.Find(Key);
			if (!V) return bRequired ? SetError(OutError, std::string(What) + ": '" + Key + "' is required") : true;
			if (!V->IsNumber()) return SetError(OutError, std::string(What) + ": '" + Key + "' must be a number");
			Out = V->AsNumber();
			return true;
		}

		bool IsBareHeld(const Json& J)
		{
			std::string K;
			const Json* V = nullptr;
			return J.IsObject() && SingleKey(J, K, V) && K == "held" && V->IsNumber();
		}

		bool ValidRef(const std::string& Ref)
		{
			if (Ref == "home" || Ref == "spawn") return true;
			if (Ref.size() > 3 && Ref.compare(0, 3, "pt:") == 0) return true;
			if (Ref.size() > 5 && Ref.compare(0, 5, "isle:") == 0) return true;
			// M5 (IMPL_M5 §3.3): world features the game resolves. "lair:<id>[.bed|.mouth|.shelf|.seep]"
			// ("lair:home" = his claimed lair, else Mávastakkr; "lair:near" = the nearest) and "place:<Places.json id>".
			if (Ref.size() > 5 && Ref.compare(0, 5, "lair:") == 0) return true;
			if (Ref.size() > 6 && Ref.compare(0, 6, "place:") == 0) return true;
			return false;
		}
	}

	// --- points ------------------------------------------------------------------------------

	bool PointRef::FromJson(const Json& J, PointRef& Out, std::string* OutError)
	{
		Out = PointRef();
		if (J.IsString())
		{
			if (!ValidRef(J.AsString()))
				return SetError(OutError, "point '" + J.AsString() + "' must be [x,y], [x,y,z], \"pt:<name>\", \"home\", \"spawn\" or \"isle:<id>\"");
			Out.Ref = J.AsString();
			return true;
		}
		if (J.IsArray() && (J.Size() == 2 || J.Size() == 3))
		{
			for (size_t i = 0; i < J.Size(); ++i)
				if (!J[i].IsNumber()) return SetError(OutError, "point coordinates must be numbers");
			Out.bLiteral = true;
			Out.bHasZ = J.Size() == 3;
			Out.Literal = Vec3(J[0].AsNumber(), J[1].AsNumber(), Out.bHasZ ? J[2].AsNumber() : 0.0);
			return true;
		}
		return SetError(OutError, "a point must be [x,y], [x,y,z] or a reference string");
	}

	Json PointRef::ToJson() const
	{
		if (!bLiteral) return Json(Ref);
		Json A = Json::MakeArray();
		A.Push(Literal.X);
		A.Push(Literal.Y);
		if (bHasZ) A.Push(Literal.Z);
		return A;
	}

	bool ResolvePoint(const PointRef& P, const CondEnv& Env, Vec3& OutM)
	{
		if (P.bLiteral) { OutM = P.Literal; return true; }
		if (P.Ref.empty()) return false;
		if (P.Ref.compare(0, 3, "pt:") == 0)
		{
			if (!Env.Points) return false;
			const auto It = Env.Points->find(P.Ref.substr(3));
			if (It == Env.Points->end()) return false;
			OutM = It->second;
			return true;
		}
		return Env.World && Env.World->ResolvePoint(P.Ref, OutM);
	}

	// --- names and comparisons ----------------------------------------------------------------

	const char* CondTypeName(CondType Type)
	{
		switch (Type)
		{
		case CondType::Always: return "always";
		case CondType::Never: return "never";
		case CondType::All: return "all";
		case CondType::Any: return "any";
		case CondType::Not: return "not";
		case CondType::Near: return "near";
		case CondType::AglMax: return "aglMax";
		case CondType::AglMin: return "aglMin";
		case CondType::Grounded: return "grounded";
		case CondType::Airborne: return "airborne";
		case CondType::Swimming: return "swimming";
		case CondType::SpeedMax: return "speedMax";
		case CondType::SpeedMin: return "speedMin";
		case CondType::Held: return "held";
		case CondType::TimeOfDay: return "timeOfDay";
		case CondType::Flag: return "flag";
		case CondType::Regard: return "regard";
		case CondType::KinCount: return "kinCount";
		case CondType::Interact: return "interact";
		case CondType::SceneDone: return "sceneDone";
		case CondType::Said: return "said";
		case CondType::Elapsed: return "elapsed";
		case CondType::Choice: return "choice";
		case CondType::Discovered: return "discovered";
		case CondType::Visited: return "visited";
		case CondType::Perched: return "perched";
		case CondType::Sprawled: return "sprawled";
		case CondType::Need: return "need";
		}
		return "?";
	}

	bool Compare(double L, CompareOp Op, double R)
	{
		switch (Op)
		{
		case CompareOp::Eq: return L == R;
		case CompareOp::Ne: return L != R;
		case CompareOp::Ge: return L >= R;
		case CompareOp::Le: return L <= R;
		case CompareOp::Gt: return L > R;
		case CompareOp::Lt: return L < R;
		}
		return false;
	}

	// --- parsing ------------------------------------------------------------------------------

	bool Cond::FromJson(const Json& J, Cond& Out, std::string* OutError)
	{
		Out = Cond();
		if (!J.IsObject()) return SetError(OutError, "a condition must be an object");
		std::string Key;
		const Json* V = nullptr;
		if (!SingleKey(J, Key, V)) return SetError(OutError, "a condition object needs exactly one key (got " + std::to_string(J.Size()) + ")");

		if (Key == "all" || Key == "any")
		{
			const bool bAll = Key == "all";
			if (!V->IsArray()) return SetError(OutError, Key + ": must be an array of conditions");
			// SYS_Tech's shorthand: {"held":0.8} as a member of an "all" means "the OTHER members held
			// 0.8 s". Rewritten here into the explicit {"held":{"s":0.8,"cond":{"all":[...]}}} so the
			// evaluator only ever sees one form.
			int HeldAt = -1;
			for (size_t i = 0; i < V->Size(); ++i)
			{
				if (!IsBareHeld(V->At(i))) continue;
				if (!bAll) return SetError(OutError, "any[" + std::to_string(i) + "]: held: a bare number is only allowed inside \"all\"");
				if (HeldAt >= 0) return SetError(OutError, "all: more than one bare \"held\"");
				HeldAt = static_cast<int>(i);
			}
			Cond Group;
			Group.Type = bAll ? CondType::All : CondType::Any;
			for (size_t i = 0; i < V->Size(); ++i)
			{
				if (static_cast<int>(i) == HeldAt) continue;
				Cond C;
				std::string Err;
				if (!FromJson(V->At(i), C, &Err)) return SetError(OutError, Key + "[" + std::to_string(i) + "]: " + Err);
				Group.Children.push_back(std::move(C));
			}
			if (HeldAt >= 0)
			{
				const double S = V->At(static_cast<size_t>(HeldAt)).Get("held").AsNumber();
				if (S < 0.0) return SetError(OutError, "all: held: seconds must be >= 0");
				if (Group.Children.empty()) return SetError(OutError, "all: held: nothing else in the \"all\" to hold");
				Out.Type = CondType::Held;
				Out.A = S;
				Out.Children.push_back(std::move(Group));
				return true;
			}
			Out = std::move(Group);
			return true;
		}
		if (Key == "not")
		{
			Cond C;
			std::string Err;
			if (!FromJson(*V, C, &Err)) return SetError(OutError, "not: " + Err);
			Out.Type = CondType::Not;
			Out.Children.push_back(std::move(C));
			return true;
		}
		if (Key == "always" || Key == "never")
		{
			if (!V->IsBool() || !V->AsBool()) return SetError(OutError, Key + ": must be true");
			Out.Type = Key == "always" ? CondType::Always : CondType::Never;
			return true;
		}
		if (Key == "near")
		{
			if (!V->IsObject()) return SetError(OutError, "near: must be an object {at, r, aglMax}");
			if (!CheckKeys(*V, "near", { "at", "r", "aglMax" }, OutError)) return false;
			Out.Type = CondType::Near;
			const Json* At = V->Find("at");
			if (!At) return SetError(OutError, "near: 'at' is required");
			std::string Err;
			if (!PointRef::FromJson(*At, Out.At, &Err)) return SetError(OutError, "near: 'at': " + Err);
			if (!ReadNumber(*V, "near", "r", true, Out.A, OutError)) return false;
			if (Out.A < 0.0) return SetError(OutError, "near: 'r' must be >= 0");
			Out.B = -1.0;
			if (!ReadNumber(*V, "near", "aglMax", false, Out.B, OutError)) return false;
			return true;
		}
		if (Key == "aglMax" || Key == "aglMin" || Key == "speedMax" || Key == "speedMin" || Key == "elapsed")
		{
			if (!V->IsNumber()) return SetError(OutError, Key + ": must be a number");
			Out.Type = Key == "aglMax" ? CondType::AglMax : Key == "aglMin" ? CondType::AglMin : Key == "speedMax" ? CondType::SpeedMax
				: Key == "speedMin" ? CondType::SpeedMin : CondType::Elapsed;
			Out.A = V->AsNumber();
			return true;
		}
		if (Key == "grounded" || Key == "airborne" || Key == "swimming" || Key == "interact")
		{
			if (!V->IsBool()) return SetError(OutError, Key + ": must be true or false");
			Out.Type = Key == "grounded" ? CondType::Grounded : Key == "airborne" ? CondType::Airborne : Key == "swimming" ? CondType::Swimming : CondType::Interact;
			Out.bWant = V->AsBool();
			return true;
		}
		if (Key == "perched" || Key == "sprawled")
		{
			if (!V->IsBool()) return SetError(OutError, Key + ": must be true or false");
			Out.Type = Key == "perched" ? CondType::Perched : CondType::Sprawled;
			Out.bWant = V->AsBool();
			return true;
		}
		if (Key == "need")
		{
			if (!V->IsObject()) return SetError(OutError, "need: must be {\"name\":fed|wind|wear|wet,\"<op>\":value}");
			const Json* N = V->Find("name");
			if (!N || !N->IsString()) return SetError(OutError, "need: 'name' (a string) is required");
			const std::string& Name = N->AsString();
			if (Name != "fed" && Name != "wind" && Name != "wear" && Name != "wet") return SetError(OutError, "need: 'name' must be fed, wind, wear or wet");
			Out.Type = CondType::Need;
			Out.Id = Name;
			return ParseComparison(*V, "need", { "name" }, Out.Op, Out.A, OutError);
		}
		if (Key == "held")
		{
			if (V->IsNumber()) return SetError(OutError, "held: a bare number is only allowed inside \"all\" (use {\"s\":..,\"cond\":..})");
			if (!V->IsObject()) return SetError(OutError, "held: must be {\"s\":seconds,\"cond\":condition}");
			if (!CheckKeys(*V, "held", { "s", "cond" }, OutError)) return false;
			if (!ReadNumber(*V, "held", "s", true, Out.A, OutError)) return false;
			if (Out.A < 0.0) return SetError(OutError, "held: 's' must be >= 0");
			const Json* C = V->Find("cond");
			if (!C) return SetError(OutError, "held: 'cond' is required");
			Cond Child;
			std::string Err;
			if (!FromJson(*C, Child, &Err)) return SetError(OutError, "held: cond: " + Err);
			Out.Type = CondType::Held;
			Out.Children.push_back(std::move(Child));
			return true;
		}
		if (Key == "timeOfDay")
		{
			if (!V->IsObject()) return SetError(OutError, "timeOfDay: must be {\"from\":h,\"to\":h}");
			if (!CheckKeys(*V, "timeOfDay", { "from", "to" }, OutError)) return false;
			Out.Type = CondType::TimeOfDay;
			if (!ReadNumber(*V, "timeOfDay", "from", true, Out.A, OutError)) return false;
			if (!ReadNumber(*V, "timeOfDay", "to", true, Out.B, OutError)) return false;
			if (Out.A < 0.0 || Out.A > 24.0 || Out.B < 0.0 || Out.B > 24.0) return SetError(OutError, "timeOfDay: hours must be within 0..24");
			return true;
		}
		if (Key == "flag")
		{
			Out.Type = CondType::Flag;
			if (V->IsString())
			{
				if (V->AsString().empty()) return SetError(OutError, "flag: the name is empty");
				Out.Id = V->AsString();
				Out.Op = CompareOp::Ne;
				Out.A = 0.0;
				return true;
			}
			if (!V->IsObject()) return SetError(OutError, "flag: must be a name or {\"name\":..,\"<op>\":value}");
			const Json* N = V->Find("name");
			if (!N || !N->IsString() || N->AsString().empty()) return SetError(OutError, "flag: 'name' (a string) is required");
			Out.Id = N->AsString();
			return ParseComparison(*V, "flag", { "name" }, Out.Op, Out.A, OutError);
		}
		if (Key == "regard")
		{
			if (!V->IsObject()) return SetError(OutError, "regard: must be {\"place\":id,\"<op>\":value}");
			const Json* P = V->Find("place");
			if (!P || !P->IsString() || P->AsString().empty()) return SetError(OutError, "regard: 'place' (a string) is required");
			Out.Type = CondType::Regard;
			Out.Id = P->AsString();
			return ParseComparison(*V, "regard", { "place" }, Out.Op, Out.A, OutError);
		}
		if (Key == "kinCount")
		{
			if (!V->IsObject()) return SetError(OutError, "kinCount: must be {\"<op>\":value}");
			Out.Type = CondType::KinCount;
			return ParseComparison(*V, "kinCount", {}, Out.Op, Out.A, OutError);
		}
		if (Key == "sceneDone" || Key == "said" || Key == "discovered" || Key == "visited")
		{
			if (!V->IsString() || V->AsString().empty()) return SetError(OutError, Key + ": must be a non-empty id string");
			Out.Type = Key == "sceneDone" ? CondType::SceneDone : Key == "said" ? CondType::Said : Key == "discovered" ? CondType::Discovered : CondType::Visited;
			Out.Id = V->AsString();
			return true;
		}
		if (Key == "choice")
		{
			if (!V->IsObject()) return SetError(OutError, "choice: must be {\"beat\":id,\"is\":option}");
			if (!CheckKeys(*V, "choice", { "beat", "is" }, OutError)) return false;
			const Json* B = V->Find("beat");
			const Json* I = V->Find("is");
			if (!B || !B->IsString() || B->AsString().empty()) return SetError(OutError, "choice: 'beat' (a string) is required");
			if (!I || !I->IsString() || I->AsString().empty()) return SetError(OutError, "choice: 'is' (a string) is required");
			Out.Type = CondType::Choice;
			Out.Id = B->AsString();
			Out.Id2 = I->AsString();
			return true;
		}
		return SetError(OutError, "unknown condition '" + Key + "'");
	}

	Json Cond::ToJson() const
	{
		Json O = Json::MakeObject();
		auto Cmp = [this](Json Obj) -> Json
		{
			Obj.Set(CompareKey(Op), Json(A));
			return Obj;
		};
		switch (Type)
		{
		case CondType::Always: O.Set("always", Json(true)); break;
		case CondType::Never: O.Set("never", Json(true)); break;
		case CondType::All:
		case CondType::Any:
		{
			Json Arr = Json::MakeArray();
			for (const Cond& C : Children) Arr.Push(C.ToJson());
			O.Set(CondTypeName(Type), std::move(Arr));
			break;
		}
		case CondType::Not: O.Set("not", Children.empty() ? Json::MakeObject() : Children[0].ToJson()); break;
		case CondType::Near:
		{
			Json N = Json::MakeObject();
			N.Set("at", At.ToJson());
			N.Set("r", Json(A));
			if (B >= 0.0) N.Set("aglMax", Json(B));
			O.Set("near", std::move(N));
			break;
		}
		case CondType::AglMax: case CondType::AglMin: case CondType::SpeedMax: case CondType::SpeedMin: case CondType::Elapsed:
			O.Set(CondTypeName(Type), Json(A));
			break;
		case CondType::Grounded: case CondType::Airborne: case CondType::Swimming: case CondType::Interact:
		case CondType::Perched: case CondType::Sprawled:
			O.Set(CondTypeName(Type), Json(bWant));
			break;
		case CondType::Need:
		{
			Json N = Json::MakeObject();
			N.Set("name", Json(Id));
			O.Set("need", Cmp(std::move(N)));
			break;
		}
		case CondType::Held:
		{
			Json H = Json::MakeObject();
			H.Set("s", Json(A));
			H.Set("cond", Children.empty() ? Json::MakeObject() : Children[0].ToJson());
			O.Set("held", std::move(H));
			break;
		}
		case CondType::TimeOfDay:
		{
			Json T = Json::MakeObject();
			T.Set("from", Json(A));
			T.Set("to", Json(B));
			O.Set("timeOfDay", std::move(T));
			break;
		}
		case CondType::Flag:
			if (Op == CompareOp::Ne && A == 0.0) O.Set("flag", Json(Id));
			else
			{
				Json F = Json::MakeObject();
				F.Set("name", Json(Id));
				O.Set("flag", Cmp(std::move(F)));
			}
			break;
		case CondType::Regard:
		{
			Json R = Json::MakeObject();
			R.Set("place", Json(Id));
			O.Set("regard", Cmp(std::move(R)));
			break;
		}
		case CondType::KinCount: O.Set("kinCount", Cmp(Json::MakeObject())); break;
		case CondType::SceneDone: case CondType::Said: case CondType::Discovered: case CondType::Visited:
			O.Set(CondTypeName(Type), Json(Id));
			break;
		case CondType::Choice:
		{
			Json C = Json::MakeObject();
			C.Set("beat", Json(Id));
			C.Set("is", Json(Id2));
			O.Set("choice", std::move(C));
			break;
		}
		}
		return O;
	}

	void Cond::Collect(std::vector<const Cond*>& OutNodes) const
	{
		OutNodes.push_back(this);
		for (const Cond& C : Children) C.Collect(OutNodes);
	}

	int AssignSlots(Cond& Root, int FirstSlot)
	{
		int Next = FirstSlot;
		if (Root.Type == CondType::Held) Root.Slot = Next++;
		for (Cond& C : Root.Children) Next = AssignSlots(C, Next);
		return Next;
	}

	// --- evaluation ---------------------------------------------------------------------------

	bool Evaluate(const Cond& C, const CondEnv& Env, CondState& State, double Dt)
	{
		const StoryContext* W = Env.World;
		const Save::StoryStateData* S = Env.Story;
		switch (C.Type)
		{
		case CondType::Always: return true;
		case CondType::Never: return false;
		case CondType::All:
		{
			// No short circuit: every child runs so Held timers below a false sibling keep counting
			// (or reset) exactly as they would on their own.
			bool bAll = true;
			for (const Cond& Ch : C.Children) bAll = Evaluate(Ch, Env, State, Dt) && bAll;
			return bAll;
		}
		case CondType::Any:
		{
			bool bAny = false;
			for (const Cond& Ch : C.Children) bAny = Evaluate(Ch, Env, State, Dt) || bAny;
			return bAny;
		}
		case CondType::Not: return C.Children.empty() ? true : !Evaluate(C.Children[0], Env, State, Dt);
		case CondType::Near:
		{
			Vec3 P;
			if (!W || !ResolvePoint(C.At, Env, P)) return false;
			if (Dist2D(W->DragonPosM(), P) > C.A) return false;
			return C.B < 0.0 || W->DragonAglM() <= C.B;
		}
		case CondType::AglMax: return W && W->DragonAglM() <= C.A;
		case CondType::AglMin: return W && W->DragonAglM() >= C.A;
		case CondType::Grounded: return W && W->IsGrounded() == C.bWant;
		case CondType::Airborne: return W && (!W->IsGrounded()) == C.bWant;
		case CondType::Swimming: return W && W->IsSwimming() == C.bWant;
		case CondType::SpeedMax: return W && W->DragonSpeedMS() <= C.A;
		case CondType::SpeedMin: return W && W->DragonSpeedMS() >= C.A;
		case CondType::Held:
		{
			const bool bInner = C.Children.empty() ? false : Evaluate(C.Children[0], Env, State, Dt);
			if (C.Slot < 0) return bInner && C.A <= 0.0;   // never numbered: no memory, so only an instant hold can pass
			if (static_cast<size_t>(C.Slot) >= State.Timers.size()) State.Timers.resize(static_cast<size_t>(C.Slot) + 1, 0.0);
			double& Timer = State.Timers[static_cast<size_t>(C.Slot)];
			if (Dt > 0.0) Timer = bInner ? Timer + Dt : 0.0;
			// A hair of tolerance: eight ticks of 0.1 s sum to 0.7999..., and "held 0.8" must pass on the eighth.
			return bInner && Timer >= C.A - 1e-9;
		}
		case CondType::TimeOfDay: return W && Calendar::HourInSpan(W->HourOfDay(), C.A, C.B);
		case CondType::Flag: return W && Compare(static_cast<double>(W->GetFlag(C.Id)), C.Op, C.A);
		case CondType::Regard: return W && Compare(W->GetRegard(C.Id), C.Op, C.A);
		case CondType::KinCount: return W && Compare(static_cast<double>(W->CountKin()), C.Op, C.A);
		case CondType::Interact: return W && W->IsInteractDown() == C.bWant;
		case CondType::SceneDone: return S && S->ScenesSeen.count(C.Id) > 0;
		case CondType::Said: return S && S->Said.count(C.Id) > 0;
		case CondType::Elapsed: return Env.BeatTimeS >= C.A;
		case CondType::Choice:
		{
			if (!S) return false;
			const auto It = S->Choices.find(C.Id);
			return It != S->Choices.end() && It->second == C.Id2;
		}
		case CondType::Discovered: return W && W->IsDiscovered(C.Id);
		case CondType::Visited: return S && std::find(S->Visited.begin(), S->Visited.end(), C.Id) != S->Visited.end();
		case CondType::Perched: return W && W->IsPerched() == C.bWant;
		case CondType::Sprawled: return W && W->IsSprawled() == C.bWant;
		case CondType::Need: return W && Compare(W->GetNeed(C.Id), C.Op, C.A);
		}
		return false;
	}
}
