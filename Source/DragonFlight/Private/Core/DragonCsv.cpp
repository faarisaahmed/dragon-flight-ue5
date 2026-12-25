#include "Core/DragonCsv.h"
#include "DragonCompiler.h"

#include <cstdio>
#include <utility>

namespace DragonCore
{
	namespace
	{
		const std::string CsvEmptyCell;

		bool CsvFail(CsvTable& Out, std::string* OutError, int Line, const std::string& Msg)
		{
			// A half-read table is worse than none: callers would show some strings and silently
			// miss the rest, so a failed parse leaves Out empty.
			Out.Header.clear();
			Out.Rows.clear();
			if (OutError)
			{
				char Buf[32];
				std::snprintf(Buf, sizeof(Buf), "line %d: ", Line);
				*OutError = Buf + Msg;
			}
			return false;
		}

		/** Steps over one line ending (LF, CRLF or a lone CR) at Pos, if there is one. */
		void CsvConsumeEol(const std::string& Text, size_t& Pos, int& Line)
		{
			if (Pos < Text.size() && Text[Pos] == '\r') ++Pos;
			if (Pos < Text.size() && Text[Pos] == '\n') ++Pos;
			++Line;
		}

		bool CsvIsEol(char C) { return C == '\n' || C == '\r'; }
	}

	bool CsvTable::Parse(const std::string& Utf8, CsvTable& Out, std::string* OutError)
	{
		Out.Header.clear();
		Out.Rows.clear();

		const size_t N = Utf8.size();
		size_t Pos = 0;
		// Excel and Notepad write a byte order mark; without skipping it the first column's name
		// would carry three invisible bytes and Column("id") would never match.
		if (N >= 3 && static_cast<unsigned char>(Utf8[0]) == 0xEF && static_cast<unsigned char>(Utf8[1]) == 0xBB && static_cast<unsigned char>(Utf8[2]) == 0xBF) Pos = 3;

		int Line = 1;
		bool bHaveHeader = false;
		std::vector<std::string> Fields;

		while (Pos < N)
		{
			// Comments: '#' as the very first character of a line (a cell that must start with
			// '#' is written quoted).
			if (Utf8[Pos] == '#')
			{
				while (Pos < N && !CsvIsEol(Utf8[Pos])) ++Pos;
				CsvConsumeEol(Utf8, Pos, Line);
				continue;
			}
			// Blank lines (also lines of only spaces or tabs: a stray indent in a hand-edited
			// table is never meant as a row whose id is " ").
			{
				size_t Q = Pos;
				while (Q < N && (Utf8[Q] == ' ' || Utf8[Q] == '\t')) ++Q;
				if (Q >= N || CsvIsEol(Utf8[Q]))
				{
					Pos = Q;
					if (Pos < N) CsvConsumeEol(Utf8, Pos, Line);
					continue;
				}
			}

			const int RecordLine = Line;
			Fields.clear();
			for (;;)
			{
				std::string Field;
				if (Pos < N && Utf8[Pos] == '"')
				{
					const int QuoteLine = Line;
					++Pos;
					bool bClosed = false;
					while (Pos < N)
					{
						const char D = Utf8[Pos++];
						if (D == '"')
						{
							if (Pos < N && Utf8[Pos] == '"') { Field += '"'; ++Pos; }
							else { bClosed = true; break; }
						}
						else if (D == '\r' && Pos < N && Utf8[Pos] == '\n')
						{
							// A table saved on Windows would put CRLF inside multi-line cells;
							// UI text wants plain '\n' whatever editor last touched the file.
							Field += '\n';
							++Pos;
							++Line;
						}
						else
						{
							if (D == '\n') ++Line;
							Field += D;
						}
					}
					if (!bClosed) return CsvFail(Out, OutError, QuoteLine, "unterminated quote");
					if (Pos < N && Utf8[Pos] != ',' && !CsvIsEol(Utf8[Pos])) return CsvFail(Out, OutError, Line, "text after a closing quote");
				}
				else
				{
					// Unquoted: exact text up to the next comma or line end (no trimming, so a
					// deliberate leading space in a string survives).
					const size_t Start = Pos;
					while (Pos < N && Utf8[Pos] != ',' && !CsvIsEol(Utf8[Pos])) ++Pos;
					Field.assign(Utf8, Start, Pos - Start);
				}
				Fields.push_back(std::move(Field));

				if (Pos >= N) break;
				if (Utf8[Pos] == ',') { ++Pos; continue; }   // another field follows (empty if the line ends here)
				CsvConsumeEol(Utf8, Pos, Line);
				break;
			}

			if (!bHaveHeader)
			{
				Out.Header = Fields;
				bHaveHeader = true;
				continue;
			}
			if (Fields.size() > Out.Header.size())
			{
				char Buf[64];
				std::snprintf(Buf, sizeof(Buf), "%d fields, header has %d", static_cast<int>(Fields.size()), static_cast<int>(Out.Header.size()));
				return CsvFail(Out, OutError, RecordLine, Buf);
			}
			// Short rows are padded: a trailing optional column (notes) may be left off.
			Fields.resize(Out.Header.size());
			Out.Rows.push_back(Fields);
		}
		return true;
	}

	int CsvTable::Column(const std::string& Name) const
	{
		for (size_t i = 0; i < Header.size(); ++i)
			if (Header[i] == Name) return static_cast<int>(i);
		return -1;
	}

	const std::string& CsvTable::Cell(size_t Row, int Col) const
	{
		if (Row >= Rows.size() || Col < 0) return CsvEmptyCell;
		const std::vector<std::string>& R = Rows[Row];
		const size_t C = static_cast<size_t>(Col);
		return C < R.size() ? R[C] : CsvEmptyCell;
	}
}
