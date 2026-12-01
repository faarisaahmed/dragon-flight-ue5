#pragma once

// UE-free (see DragonCoreTypes.h). One JSON reader/writer for everything the story, dialogue,
// scene and save code reads, so the same parser runs in the game and in Tests/Core.

#include <cstdint>
#include <cstddef>
#include <string>
#include <vector>

namespace DragonCore
{
	/**
	 * A JSON value (RFC 8259). Objects keep their members in insertion order so dumps are stable
	 * and diffable. Lookups are linear: fine for story data (tens of keys); anything bigger is
	 * copied into a std::map by its owner (DialogueTable does).
	 *
	 * Reading never fails loudly: a missing key or a wrong type gives a null (or the default),
	 * so loaders check types themselves and report "chapters/ch00_test.json: beat b03: 'r' must
	 * be a number" rather than crash on a typo.
	 *
	 * Strings are UTF-8 throughout. \uXXXX escapes (with surrogate pairs) decode to UTF-8;
	 * non-ASCII is written back verbatim.
	 */
	class Json
	{
	public:
		enum class EType : uint8_t { Null, Bool, Number, String, Array, Object };

		Json() = default;
		Json(std::nullptr_t) {}
		Json(bool InB) : T(EType::Bool), B(InB) {}
		Json(int InN) : T(EType::Number), N(static_cast<double>(InN)) {}
		Json(int64_t InN) : T(EType::Number), N(static_cast<double>(InN)) {}
		Json(double InN) : T(EType::Number), N(InN) {}
		Json(const char* InS) : T(EType::String), S(InS ? InS : "") {}
		Json(std::string InS) : T(EType::String), S(static_cast<std::string&&>(InS)) {}

		static Json MakeArray();
		static Json MakeObject();
		/** A shared immutable null, returned by every failed lookup. */
		static const Json& Null();

		EType Type() const { return T; }
		bool IsNull() const { return T == EType::Null; }
		bool IsBool() const { return T == EType::Bool; }
		bool IsNumber() const { return T == EType::Number; }
		bool IsString() const { return T == EType::String; }
		bool IsArray() const { return T == EType::Array; }
		bool IsObject() const { return T == EType::Object; }

		bool AsBool(bool Default = false) const { return T == EType::Bool ? B : Default; }
		double AsNumber(double Default = 0.0) const { return T == EType::Number ? N : Default; }
		/** The number rounded to the nearest integer. */
		int64_t AsInt(int64_t Default = 0) const;
		/** The string, or an empty string for any other type. */
		const std::string& AsString() const;
		std::string StringOr(const std::string& Default) const { return T == EType::String ? S : Default; }

		// --- arrays and objects ------------------------------------------------------------
		/** Items of an array or members of an object; 0 for anything else. */
		size_t Size() const { return (T == EType::Array || T == EType::Object) ? Items.size() : 0; }
		/** An array item (or the I-th member's value of an object); null when out of range. */
		const Json& At(size_t I) const;
		const Json& operator[](size_t I) const { return At(I); }
		/** J[0]: without this, a literal 0 is ambiguous between size_t and const char*. */
		const Json& operator[](int I) const { return I < 0 ? Null() : At(static_cast<size_t>(I)); }
		/** Appends to an array. A null turns into an array first; any other type is left alone and the value dropped. */
		Json& Push(Json V);

		bool Has(const std::string& Key) const { return Find(Key) != nullptr; }
		/** An object member; null when missing or this is not an object. */
		const Json& Get(const std::string& Key) const;
		const Json& operator[](const std::string& Key) const { return Get(Key); }
		const Json& operator[](const char* Key) const { return Get(Key); }
		const Json* Find(const std::string& Key) const;
		Json* FindMutable(const std::string& Key);
		/** Sets an object member (replacing it in place if it exists). A null turns into an object first. */
		Json& Set(const std::string& Key, Json V);
		bool Remove(const std::string& Key);
		/** Object member names and values by index (insertion order). */
		const std::string& KeyAt(size_t I) const;
		const Json& ValueAt(size_t I) const { return At(I); }
		Json& MutableAt(size_t I);

		// Typed member reads with a default (wrong type = default).
		double Num(const std::string& Key, double Default = 0.0) const { return Get(Key).AsNumber(Default); }
		int64_t Int(const std::string& Key, int64_t Default = 0) const { return Get(Key).AsInt(Default); }
		bool Bool(const std::string& Key, bool Default = false) const { return Get(Key).AsBool(Default); }
		std::string Str(const std::string& Key, const std::string& Default = std::string()) const { return Get(Key).StringOr(Default); }

		/** Deep equality. Numbers compare exactly; object member ORDER is ignored. */
		bool operator==(const Json& O) const;
		bool operator!=(const Json& O) const { return !(*this == O); }

		// --- text --------------------------------------------------------------------------
		/**
		 * Parses strict JSON (a UTF-8 BOM is skipped; comments and trailing commas are errors,
		 * as in Python's json, so Tools/Story/validate.py and the game agree on what is valid).
		 * On failure Out is null and OutError reads "line 12 col 5: expected ',' or '}'".
		 */
		static bool Parse(const std::string& Utf8, Json& Out, std::string* OutError = nullptr);
		/**
		 * Writes JSON. Indent < 0: compact, one line. Indent >= 0: pretty, that many spaces per
		 * level (tab when Indent == 0). Numbers are written in the shortest form that reads back
		 * to the same double; integral values below 2^53 as integers.
		 */
		std::string Dump(int Indent = -1) const;

	private:
		EType T = EType::Null;
		bool B = false;
		double N = 0.0;
		std::string S;
		std::vector<Json> Items;          // array items, or object values
		std::vector<std::string> Keys;    // object keys, Keys[i] names Items[i]

		void DumpTo(std::string& Out, int Indent, int Depth) const;
	};
}
