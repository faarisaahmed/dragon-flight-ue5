#include "Core/DragonHuntState.h"
#include "DragonCompiler.h"

#include "Core/DragonJson.h"

#include <climits>
#include <cmath>
#include <cstdint>
#include <map>
#include <string>

namespace DragonCore
{
	namespace Hunt
	{
		namespace
		{
			// Every member is optional (M1A wrote this blob as {}), but one that is present must have the
			// right type: a save that says "captures": "two" is corrupt, not "no captures".

			bool HsFail(std::string* OutError, const std::string& Msg)
			{
				if (OutError) *OutError = Msg;
				return false;
			}

			bool HsInt64(const Json& O, const char* Key, int64_t& Out, const std::string& Ctx, std::string* OutError)
			{
				const Json* V = O.Find(Key);
				if (!V) return true;
				if (!V->IsNumber() || !std::isfinite(V->AsNumber())) return HsFail(OutError, Ctx + Key + " must be a number");
				if (std::fabs(V->AsNumber()) > 4.6e18) return HsFail(OutError, Ctx + Key + " is out of range");
				Out = V->AsInt();
				return true;
			}

			bool HsInt(const Json& O, const char* Key, int& Out, const std::string& Ctx, std::string* OutError)
			{
				int64_t L = Out;
				if (!HsInt64(O, Key, L, Ctx, OutError)) return false;
				if (L < INT_MIN || L > INT_MAX) return HsFail(OutError, Ctx + Key + " is out of range");
				Out = static_cast<int>(L);
				return true;
			}

			bool HsBool(const Json& O, const char* Key, bool& Out, const std::string& Ctx, std::string* OutError)
			{
				const Json* V = O.Find(Key);
				if (!V) return true;
				if (!V->IsBool()) return HsFail(OutError, Ctx + Key + " must be true or false");
				Out = V->AsBool();
				return true;
			}

			bool HsStr(const Json& O, const char* Key, std::string& Out, const std::string& Ctx, std::string* OutError)
			{
				const Json* V = O.Find(Key);
				if (!V) return true;
				if (!V->IsString()) return HsFail(OutError, Ctx + Key + " must be a string");
				Out = V->AsString();
				return true;
			}

			bool HsObj(const Json& O, const char* Key, const Json*& Out, const std::string& Ctx, std::string* OutError)
			{
				Out = O.Find(Key);
				if (!Out) return true;
				if (!Out->IsObject()) return HsFail(OutError, Ctx + Key + " must be an object");
				return true;
			}
		}

		Json HuntStateData::ToJson() const
		{
			Json J = Json::MakeObject();
			J.Set("captures", Captures);
			J.Set("escapes", Escapes);
			// Only once there has been an escape: a fresh saga's blob stays small.
			if (!LastEscapeCamp.empty() || !LastEscapeMethod.empty() || LastEscapeDay >= 0)
			{
				Json L = Json::MakeObject();
				L.Set("camp", LastEscapeCamp);
				L.Set("method", LastEscapeMethod);
				L.Set("day", LastEscapeDay);
				J.Set("lastEscape", L);
			}
			Json C = Json::MakeObject();
			for (const auto& It : Camps)
			{
				Json One = Json::MakeObject();
				One.Set("scouted", It.second.bScouted);
				One.Set("rackBurntDay", It.second.RackBurntDay);
				One.Set("netsStock", It.second.NetsStock);
				C.Set(It.first, One);
			}
			J.Set("camps", C);
			Json H = Json::MakeObject();
			for (const auto& It : Heat) H.Set(It.first, It.second);
			J.Set("heat", H);
			return J;
		}

		bool HuntStateData::FromJson(const Json& J, HuntStateData& Out, std::string* OutError)
		{
			if (!J.IsObject()) return HsFail(OutError, "Hunt: not an object");
			HuntStateData D;
			const std::string Ctx = "Hunt.";
			if (!HsInt(J, "captures", D.Captures, Ctx, OutError)) return false;
			if (!HsInt(J, "escapes", D.Escapes, Ctx, OutError)) return false;

			const Json* L = nullptr;
			if (!HsObj(J, "lastEscape", L, Ctx, OutError)) return false;
			if (L)
			{
				const std::string LCtx = "Hunt.lastEscape.";
				if (!HsStr(*L, "camp", D.LastEscapeCamp, LCtx, OutError)) return false;
				if (!HsStr(*L, "method", D.LastEscapeMethod, LCtx, OutError)) return false;
				if (!HsInt64(*L, "day", D.LastEscapeDay, LCtx, OutError)) return false;
			}

			const Json* C = nullptr;
			if (!HsObj(J, "camps", C, Ctx, OutError)) return false;
			if (C)
			{
				for (size_t i = 0; i < C->Size(); ++i)
				{
					const std::string& Id = C->KeyAt(i);
					const Json& V = C->ValueAt(i);
					const std::string CCtx = "Hunt.camps." + Id;
					if (!V.IsObject()) return HsFail(OutError, CCtx + " must be an object");
					CampState S;
					const std::string MCtx = CCtx + ".";
					if (!HsBool(V, "scouted", S.bScouted, MCtx, OutError)) return false;
					if (!HsInt64(V, "rackBurntDay", S.RackBurntDay, MCtx, OutError)) return false;
					if (!HsInt(V, "netsStock", S.NetsStock, MCtx, OutError)) return false;
					D.Camps[Id] = S;
				}
			}

			const Json* H = nullptr;
			if (!HsObj(J, "heat", H, Ctx, OutError)) return false;
			if (H)
			{
				for (size_t i = 0; i < H->Size(); ++i)
				{
					const Json& V = H->ValueAt(i);
					if (!V.IsNumber() || !std::isfinite(V.AsNumber())) return HsFail(OutError, "Hunt.heat." + H->KeyAt(i) + " must be a number");
					D.Heat[H->KeyAt(i)] = V.AsNumber();
				}
			}

			Out = D;
			return true;
		}

		bool HuntStateData::operator==(const HuntStateData& O) const
		{
			return Captures == O.Captures && Escapes == O.Escapes && LastEscapeCamp == O.LastEscapeCamp &&
				LastEscapeMethod == O.LastEscapeMethod && LastEscapeDay == O.LastEscapeDay && Camps == O.Camps && Heat == O.Heat;
		}
	}
}
