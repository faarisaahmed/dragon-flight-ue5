#include "Core/DragonJson.h"
#include "DragonCompiler.h"

#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <utility>

namespace DragonCore
{
	namespace
	{
		const std::string EmptyString;

		/** Recursive-descent reader over a UTF-8 buffer. Errors record line and column of the first problem. */
		class Reader
		{
		public:
			explicit Reader(const std::string& InText) : Text(InText) {}

			bool Run(Json& Out, std::string* OutError)
			{
				// UTF-8 byte order mark
				if (Text.size() >= 3 && static_cast<unsigned char>(Text[0]) == 0xEF && static_cast<unsigned char>(Text[1]) == 0xBB && static_cast<unsigned char>(Text[2]) == 0xBF) Pos = 3;
				SkipSpace();
				if (!Value(Out, 0)) return Fail(OutError);
				SkipSpace();
				if (Pos != Text.size()) { Error("unexpected text after the value"); return Fail(OutError); }
				return true;
			}

		private:
			const std::string& Text;
			size_t Pos = 0;
			std::string Err;
			size_t ErrPos = 0;

			static constexpr int MaxDepth = 128;

			bool Fail(std::string* OutError)
			{
				if (OutError)
				{
					int Line = 1, Col = 1;
					for (size_t i = 0; i < ErrPos && i < Text.size(); ++i)
					{
						if (Text[i] == '\n') { ++Line; Col = 1; }
						else ++Col;
					}
					char Buf[48];
					std::snprintf(Buf, sizeof(Buf), "line %d col %d: ", Line, Col);
					*OutError = Buf + Err;
				}
				return false;
			}

			bool Error(const char* Msg)
			{
				if (Err.empty()) { Err = Msg; ErrPos = Pos; }
				return false;
			}

			void SkipSpace()
			{
				while (Pos < Text.size())
				{
					const char C = Text[Pos];
					if (C == ' ' || C == '\t' || C == '\n' || C == '\r') ++Pos;
					else break;
				}
			}

			bool Literal(const char* Word)
			{
				const size_t L = std::char_traits<char>::length(Word);
				if (Text.compare(Pos, L, Word) != 0) return Error("unknown literal (expected true, false or null)");
				Pos += L;
				return true;
			}

			bool Value(Json& Out, int Depth)
			{
				if (Depth > MaxDepth) return Error("nested too deeply");
				if (Pos >= Text.size()) return Error("unexpected end of text");
				const char C = Text[Pos];
				switch (C)
				{
				case '{': return ObjectValue(Out, Depth);
				case '[': return ArrayValue(Out, Depth);
				case '"': { std::string S; if (!StringValue(S)) return false; Out = Json(std::move(S)); return true; }
				case 't': if (!Literal("true")) return false; Out = Json(true); return true;
				case 'f': if (!Literal("false")) return false; Out = Json(false); return true;
				case 'n': if (!Literal("null")) return false; Out = Json(); return true;
				default:
					if (C == '-' || (C >= '0' && C <= '9')) return NumberValue(Out);
					return Error("expected a value");
				}
			}

			bool NumberValue(Json& Out)
			{
				const size_t Start = Pos;
				if (Text[Pos] == '-') ++Pos;
				if (Pos >= Text.size()) return Error("bad number");
				if (Text[Pos] == '0') ++Pos;
				else if (Text[Pos] >= '1' && Text[Pos] <= '9') { while (Pos < Text.size() && Text[Pos] >= '0' && Text[Pos] <= '9') ++Pos; }
				else return Error("bad number");
				if (Pos < Text.size() && Text[Pos] == '.')
				{
					++Pos;
					if (Pos >= Text.size() || Text[Pos] < '0' || Text[Pos] > '9') return Error("bad number: digits must follow '.'");
					while (Pos < Text.size() && Text[Pos] >= '0' && Text[Pos] <= '9') ++Pos;
				}
				if (Pos < Text.size() && (Text[Pos] == 'e' || Text[Pos] == 'E'))
				{
					++Pos;
					if (Pos < Text.size() && (Text[Pos] == '+' || Text[Pos] == '-')) ++Pos;
					if (Pos >= Text.size() || Text[Pos] < '0' || Text[Pos] > '9') return Error("bad number: digits must follow the exponent");
					while (Pos < Text.size() && Text[Pos] >= '0' && Text[Pos] <= '9') ++Pos;
				}
				// strtod is locale-dependent in principle; the game and the tests run in the "C" locale.
				const std::string Num = Text.substr(Start, Pos - Start);
				Out = Json(std::strtod(Num.c_str(), nullptr));
				return true;
			}

			static void AppendUtf8(std::string& S, uint32_t Cp)
			{
				if (Cp < 0x80) S += static_cast<char>(Cp);
				else if (Cp < 0x800) { S += static_cast<char>(0xC0 | (Cp >> 6)); S += static_cast<char>(0x80 | (Cp & 0x3F)); }
				else if (Cp < 0x10000) { S += static_cast<char>(0xE0 | (Cp >> 12)); S += static_cast<char>(0x80 | ((Cp >> 6) & 0x3F)); S += static_cast<char>(0x80 | (Cp & 0x3F)); }
				else { S += static_cast<char>(0xF0 | (Cp >> 18)); S += static_cast<char>(0x80 | ((Cp >> 12) & 0x3F)); S += static_cast<char>(0x80 | ((Cp >> 6) & 0x3F)); S += static_cast<char>(0x80 | (Cp & 0x3F)); }
			}

			bool Hex4(uint32_t& Out)
			{
				if (Pos + 4 > Text.size()) return Error("bad \\u escape");
				Out = 0;
				for (int i = 0; i < 4; ++i)
				{
					const char C = Text[Pos++];
					Out <<= 4;
					if (C >= '0' && C <= '9') Out |= static_cast<uint32_t>(C - '0');
					else if (C >= 'a' && C <= 'f') Out |= static_cast<uint32_t>(C - 'a' + 10);
					else if (C >= 'A' && C <= 'F') Out |= static_cast<uint32_t>(C - 'A' + 10);
					else return Error("bad \\u escape");
				}
				return true;
			}

			bool StringValue(std::string& Out)
			{
				++Pos;   // opening quote
				while (true)
				{
					if (Pos >= Text.size()) return Error("unterminated string");
					const char C = Text[Pos];
					if (C == '"') { ++Pos; return true; }
					if (static_cast<unsigned char>(C) < 0x20) return Error("control character in string (escape it)");
					if (C != '\\') { Out += C; ++Pos; continue; }
					++Pos;
					if (Pos >= Text.size()) return Error("unterminated string");
					const char E = Text[Pos++];
					switch (E)
					{
					case '"': Out += '"'; break;
					case '\\': Out += '\\'; break;
					case '/': Out += '/'; break;
					case 'b': Out += '\b'; break;
					case 'f': Out += '\f'; break;
					case 'n': Out += '\n'; break;
					case 'r': Out += '\r'; break;
					case 't': Out += '\t'; break;
					case 'u':
					{
						uint32_t Cp = 0;
						if (!Hex4(Cp)) return false;
						if (Cp >= 0xD800 && Cp <= 0xDBFF)
						{
							// a high surrogate must be followed by \u and a low one
							if (Pos + 2 > Text.size() || Text[Pos] != '\\' || Text[Pos + 1] != 'u') return Error("lone surrogate in \\u escape");
							Pos += 2;
							uint32_t Lo = 0;
							if (!Hex4(Lo)) return false;
							if (Lo < 0xDC00 || Lo > 0xDFFF) return Error("bad surrogate pair");
							Cp = 0x10000 + ((Cp - 0xD800) << 10) + (Lo - 0xDC00);
						}
						else if (Cp >= 0xDC00 && Cp <= 0xDFFF) return Error("lone surrogate in \\u escape");
						AppendUtf8(Out, Cp);
						break;
					}
					default: --Pos; return Error("bad escape");
					}
				}
			}

			bool ArrayValue(Json& Out, int Depth)
			{
				++Pos;
				Out = Json::MakeArray();
				SkipSpace();
				if (Pos < Text.size() && Text[Pos] == ']') { ++Pos; return true; }
				while (true)
				{
					SkipSpace();
					Json Item;
					if (!Value(Item, Depth + 1)) return false;
					Out.Push(std::move(Item));
					SkipSpace();
					if (Pos >= Text.size()) return Error("unterminated array");
					if (Text[Pos] == ',') { ++Pos; SkipSpace(); if (Pos < Text.size() && Text[Pos] == ']') return Error("trailing comma"); continue; }
					if (Text[Pos] == ']') { ++Pos; return true; }
					return Error("expected ',' or ']'");
				}
			}

			bool ObjectValue(Json& Out, int Depth)
			{
				++Pos;
				Out = Json::MakeObject();
				SkipSpace();
				if (Pos < Text.size() && Text[Pos] == '}') { ++Pos; return true; }
				while (true)
				{
					SkipSpace();
					if (Pos >= Text.size() || Text[Pos] != '"') return Error("expected a quoted member name");
					std::string Key;
					if (!StringValue(Key)) return false;
					if (Out.Has(Key)) { return Error("duplicate member name"); }
					SkipSpace();
					if (Pos >= Text.size() || Text[Pos] != ':') return Error("expected ':'");
					++Pos;
					SkipSpace();
					Json V;
					if (!Value(V, Depth + 1)) return false;
					Out.Set(Key, std::move(V));
					SkipSpace();
					if (Pos >= Text.size()) return Error("unterminated object");
					if (Text[Pos] == ',') { ++Pos; SkipSpace(); if (Pos < Text.size() && Text[Pos] == '}') return Error("trailing comma"); continue; }
					if (Text[Pos] == '}') { ++Pos; return true; }
					return Error("expected ',' or '}'");
				}
			}
		};

		void AppendEscaped(std::string& Out, const std::string& S)
		{
			Out += '"';
			for (const char C : S)
			{
				switch (C)
				{
				case '"': Out += "\\\""; break;
				case '\\': Out += "\\\\"; break;
				case '\n': Out += "\\n"; break;
				case '\r': Out += "\\r"; break;
				case '\t': Out += "\\t"; break;
				case '\b': Out += "\\b"; break;
				case '\f': Out += "\\f"; break;
				default:
					if (static_cast<unsigned char>(C) < 0x20)
					{
						char Buf[8];
						std::snprintf(Buf, sizeof(Buf), "\\u%04x", static_cast<unsigned>(static_cast<unsigned char>(C)));
						Out += Buf;
					}
					else Out += C;   // UTF-8 passes through untouched
				}
			}
			Out += '"';
		}

		void AppendNumber(std::string& Out, double V)
		{
			if (!std::isfinite(V)) { Out += "null"; return; }   // JSON has no NaN/inf
			if (V == std::floor(V) && std::fabs(V) < 9007199254740992.0)
			{
				char Buf[32];
				std::snprintf(Buf, sizeof(Buf), "%lld", static_cast<long long>(V));
				Out += Buf;
				return;
			}
			// shortest of %.15g / %.16g / %.17g that reads back exactly
			char Buf[40];
			for (int Prec = 15; Prec <= 17; ++Prec)
			{
				std::snprintf(Buf, sizeof(Buf), "%.*g", Prec, V);
				if (std::strtod(Buf, nullptr) == V) break;
			}
			Out += Buf;
		}

		void Newline(std::string& Out, int Indent, int Depth)
		{
			Out += '\n';
			if (Indent == 0) Out.append(static_cast<size_t>(Depth), '\t');
			else Out.append(static_cast<size_t>(Depth * Indent), ' ');
		}
	}

	Json Json::MakeArray()
	{
		Json J;
		J.T = EType::Array;
		return J;
	}

	Json Json::MakeObject()
	{
		Json J;
		J.T = EType::Object;
		return J;
	}

	const Json& Json::Null()
	{
		static const Json N;
		return N;
	}

	int64_t Json::AsInt(int64_t Default) const
	{
		if (T != EType::Number || !std::isfinite(N)) return Default;
		return static_cast<int64_t>(std::llround(N));
	}

	const std::string& Json::AsString() const
	{
		return T == EType::String ? S : EmptyString;
	}

	const Json& Json::At(size_t I) const
	{
		if ((T != EType::Array && T != EType::Object) || I >= Items.size()) return Null();
		return Items[I];
	}

	Json& Json::MutableAt(size_t I)
	{
		static Json Sink;   // writes to a bad index land here and are thrown away
		if ((T != EType::Array && T != EType::Object) || I >= Items.size()) { Sink = Json(); return Sink; }
		return Items[I];
	}

	Json& Json::Push(Json V)
	{
		if (T == EType::Null) T = EType::Array;
		if (T != EType::Array) return *this;
		Items.push_back(std::move(V));
		return *this;
	}

	const Json* Json::Find(const std::string& Key) const
	{
		if (T != EType::Object) return nullptr;
		for (size_t i = 0; i < Keys.size(); ++i)
			if (Keys[i] == Key) return &Items[i];
		return nullptr;
	}

	Json* Json::FindMutable(const std::string& Key)
	{
		if (T != EType::Object) return nullptr;
		for (size_t i = 0; i < Keys.size(); ++i)
			if (Keys[i] == Key) return &Items[i];
		return nullptr;
	}

	const Json& Json::Get(const std::string& Key) const
	{
		const Json* J = Find(Key);
		return J ? *J : Null();
	}

	Json& Json::Set(const std::string& Key, Json V)
	{
		if (T == EType::Null) T = EType::Object;
		if (T != EType::Object) return *this;
		if (Json* Existing = FindMutable(Key)) { *Existing = std::move(V); return *this; }
		Keys.push_back(Key);
		Items.push_back(std::move(V));
		return *this;
	}

	bool Json::Remove(const std::string& Key)
	{
		if (T != EType::Object) return false;
		for (size_t i = 0; i < Keys.size(); ++i)
		{
			if (Keys[i] != Key) continue;
			Keys.erase(Keys.begin() + static_cast<std::ptrdiff_t>(i));
			Items.erase(Items.begin() + static_cast<std::ptrdiff_t>(i));
			return true;
		}
		return false;
	}

	const std::string& Json::KeyAt(size_t I) const
	{
		if (T != EType::Object || I >= Keys.size()) return EmptyString;
		return Keys[I];
	}

	bool Json::operator==(const Json& O) const
	{
		if (T != O.T) return false;
		switch (T)
		{
		case EType::Null: return true;
		case EType::Bool: return B == O.B;
		case EType::Number: return N == O.N;
		case EType::String: return S == O.S;
		case EType::Array:
			if (Items.size() != O.Items.size()) return false;
			for (size_t i = 0; i < Items.size(); ++i) if (Items[i] != O.Items[i]) return false;
			return true;
		case EType::Object:
			if (Items.size() != O.Items.size()) return false;
			for (size_t i = 0; i < Keys.size(); ++i)
			{
				const Json* Other = O.Find(Keys[i]);
				if (!Other || *Other != Items[i]) return false;
			}
			return true;
		}
		return false;
	}

	bool Json::Parse(const std::string& Utf8, Json& Out, std::string* OutError)
	{
		Out = Json();
		Reader R(Utf8);
		Json V;
		if (!R.Run(V, OutError)) return false;
		Out = std::move(V);
		return true;
	}

	std::string Json::Dump(int Indent) const
	{
		std::string Out;
		DumpTo(Out, Indent, 0);
		return Out;
	}

	void Json::DumpTo(std::string& Out, int Indent, int Depth) const
	{
		switch (T)
		{
		case EType::Null: Out += "null"; return;
		case EType::Bool: Out += B ? "true" : "false"; return;
		case EType::Number: AppendNumber(Out, N); return;
		case EType::String: AppendEscaped(Out, S); return;
		case EType::Array:
		{
			if (Items.empty()) { Out += "[]"; return; }
			// short arrays of plain values stay on one line even when pretty ([x, y, z] points)
			bool bFlat = Indent >= 0 && Items.size() <= 4;
			for (const Json& I : Items) bFlat = bFlat && (I.T == EType::Number || I.T == EType::Bool || I.T == EType::Null);
			Out += '[';
			for (size_t i = 0; i < Items.size(); ++i)
			{
				if (i) Out += (Indent >= 0 && bFlat) ? ", " : ",";
				if (Indent >= 0 && !bFlat) Newline(Out, Indent, Depth + 1);
				Items[i].DumpTo(Out, Indent, Depth + 1);
			}
			if (Indent >= 0 && !bFlat) Newline(Out, Indent, Depth);
			Out += ']';
			return;
		}
		case EType::Object:
		{
			if (Items.empty()) { Out += "{}"; return; }
			Out += '{';
			for (size_t i = 0; i < Items.size(); ++i)
			{
				if (i) Out += ',';
				if (Indent >= 0) Newline(Out, Indent, Depth + 1);
				AppendEscaped(Out, Keys[i]);
				Out += Indent >= 0 ? ": " : ":";
				Items[i].DumpTo(Out, Indent, Depth + 1);
			}
			if (Indent >= 0) Newline(Out, Indent, Depth);
			Out += '}';
			return;
		}
		}
	}
}
