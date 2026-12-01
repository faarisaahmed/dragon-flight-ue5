// DragonCore::Json: the one parser the story, dialogue, scene and save code share.

#include "dtest.h"
#include "Core/DragonJson.h"

using DragonCore::Json;

TEST_CASE("json: parse scalars and structure")
{
	Json J;
	std::string Err;
	REQUIRE_MSG(Json::Parse(R"({"a": 1, "b": [true, false, null], "c": {"d": "e"}, "n": -2.5e2})", J, &Err), Err);
	CHECK(J.IsObject());
	CHECK_EQ(J.Size(), 4u);
	CHECK_EQ(J["a"].AsInt(), 1);
	CHECK(J["b"].IsArray());
	CHECK(J["b"][0].AsBool() == true);
	CHECK(J["b"][2].IsNull());
	CHECK_EQ_STR(J["c"]["d"].AsString(), "e");
	CHECK_NEAR(J["n"].AsNumber(), -250.0, 0.0);
	CHECK(J["missing"].IsNull());
	CHECK(J["missing"]["deeper"].IsNull());
	CHECK_EQ(J.Int("missing", 7), 7);
	CHECK_EQ_STR(J.KeyAt(2), "c");
}

TEST_CASE("json: unicode escapes and raw UTF-8")
{
	Json J;
	REQUIRE(Json::Parse(R"(["Var\u00f0ey", "Þrándr", "\ud83d\ude00", "tab\tq\"uote"])", J));
	CHECK_EQ_STR(J[0].AsString(), "Varðey");
	CHECK_EQ_STR(J[1].AsString(), "Þrándr");
	CHECK_EQ_STR(J[2].AsString(), "\xF0\x9F\x98\x80");
	CHECK_EQ_STR(J[3].AsString(), "tab\tq\"uote");
	// written back: UTF-8 verbatim, control characters escaped
	CHECK_EQ_STR(J.Dump(), "[\"Varðey\",\"Þrándr\",\"\xF0\x9F\x98\x80\",\"tab\\tq\\\"uote\"]");
}

TEST_CASE("json: strict errors carry line and column")
{
	Json J;
	std::string Err;
	CHECK(!Json::Parse("{\"a\": 1,}", J, &Err));
	CHECK_MSG(Err.find("trailing comma") != std::string::npos, Err);
	CHECK(!Json::Parse("{\n  \"a\": 1\n  \"b\": 2\n}", J, &Err));
	CHECK_MSG(Err.find("line 3") == 0, Err);
	CHECK(!Json::Parse("// comment\n{}", J, &Err));
	CHECK(!Json::Parse("{\"a\":1,\"a\":2}", J, &Err));
	CHECK_MSG(Err.find("duplicate") != std::string::npos, Err);
	CHECK(!Json::Parse("[1, 2", J, &Err));
	CHECK(!Json::Parse("01", J, &Err));
	CHECK(!Json::Parse("\"\\ud800\"", J, &Err));
	CHECK(J.IsNull());
	// a BOM is fine
	CHECK(Json::Parse("\xEF\xBB\xBF{}", J, &Err));
}

TEST_CASE("json: numbers round-trip exactly")
{
	const double Values[] = { 0.0, 1.0, -3.0, 15.5, 0.1, 1.0 / 3.0, -194.9, 1e-7, 123456789.125, 9007199254740991.0, 1e300 };
	for (double V : Values)
	{
		Json Back;
		REQUIRE(Json::Parse(Json(V).Dump(), Back));
		CHECK_EQ(Back.AsNumber(), V);
	}
	CHECK_EQ_STR(Json(15.5).Dump(), "15.5");
	CHECK_EQ_STR(Json(42).Dump(), "42");
	CHECK_EQ_STR(Json(0.1).Dump(), "0.1");
}

TEST_CASE("json: build, set, remove, compare")
{
	Json O = Json::MakeObject();
	O.Set("b", 2).Set("a", 1);
	O.Set("b", 3);   // replaced in place, order kept
	CHECK_EQ_STR(O.Dump(), "{\"b\":3,\"a\":1}");
	Json P = Json::MakeObject();
	P.Set("a", 1).Set("b", 3);
	CHECK(O == P);   // member order ignored
	CHECK(O.Remove("a"));
	CHECK(!O.Remove("a"));
	CHECK(O != P);
	Json A;
	A.Push(1).Push("x");   // null becomes an array
	CHECK(A.IsArray());
	CHECK_EQ(A.Size(), 2u);
	Json S("str");
	S.Push(5);             // not an array: ignored
	CHECK(S.IsString());
}

TEST_CASE("json: pretty output parses back to the same value")
{
	Json J;
	REQUIRE(Json::Parse(R"({"pos": [1.5, -2, 3], "list": [{"x": 1}, {"y": [true]}], "empty": {}, "e2": []})", J));
	for (int Indent : { -1, 0, 2 })
	{
		Json Back;
		std::string Err;
		REQUIRE_MSG(Json::Parse(J.Dump(Indent), Back, &Err), Err);
		CHECK(Back == J);
	}
	CHECK(J.Dump(2).find("[1.5, -2, 3]") != std::string::npos);   // short number arrays stay on one line
}
