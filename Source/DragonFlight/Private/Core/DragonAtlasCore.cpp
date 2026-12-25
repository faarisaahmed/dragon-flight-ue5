#include "Core/DragonAtlasCore.h"
#include "DragonCompiler.h"

#include "Core/DragonJson.h"

#include <algorithm>
#include <climits>
#include <cmath>
#include <cstdint>
#include <map>
#include <string>
#include <vector>

// Mór's Chart, the model (IMPL_M3 §3.1; DragonAtlasCore.h is the normative spec). Everything here
// is plain arithmetic on byte grids, so the subsystem can stamp four times a second and upload only
// what changed, and Tests/Core pins every number on the dev Mac.

namespace DragonCore
{
	namespace Atlas
	{
		namespace
		{
			double AtClamp(double X, double Lo, double Hi)
			{
				return X < Lo ? Lo : (X > Hi ? Hi : X);
			}

			int AtClampI(int X, int Lo, int Hi)
			{
				return X < Lo ? Lo : (X > Hi ? Hi : X);
			}

			/** Round half up (callers pass values >= 0, where this is round-to-nearest). */
			int AtRoundPos(double X)
			{
				return static_cast<int>(std::floor(X + 0.5));
			}

			uint8_t AtByte(double X)
			{
				return static_cast<uint8_t>(AtClampI(AtRoundPos(X), 0, 255));
			}

			double AtSmooth01(double T)
			{
				const double C = AtClamp(T, 0.0, 1.0);
				return C * C * (3.0 - 2.0 * C);
			}

			// --- Base64 (RFC 4648 §4, with padding) ----------------------------------------------------

			const char AtB64Chars[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

			std::string AtB64Encode(const std::vector<uint8_t>& In)
			{
				std::string Out;
				Out.reserve((In.size() + 2) / 3 * 4);
				size_t I = 0;
				for (; I + 3 <= In.size(); I += 3)
				{
					const uint32_t W = (uint32_t(In[I]) << 16) | (uint32_t(In[I + 1]) << 8) | uint32_t(In[I + 2]);
					Out.push_back(AtB64Chars[(W >> 18) & 63]);
					Out.push_back(AtB64Chars[(W >> 12) & 63]);
					Out.push_back(AtB64Chars[(W >> 6) & 63]);
					Out.push_back(AtB64Chars[W & 63]);
				}
				const size_t Rest = In.size() - I;
				if (Rest == 1)
				{
					const uint32_t W = uint32_t(In[I]) << 16;
					Out.push_back(AtB64Chars[(W >> 18) & 63]);
					Out.push_back(AtB64Chars[(W >> 12) & 63]);
					Out.push_back('=');
					Out.push_back('=');
				}
				else if (Rest == 2)
				{
					const uint32_t W = (uint32_t(In[I]) << 16) | (uint32_t(In[I + 1]) << 8);
					Out.push_back(AtB64Chars[(W >> 18) & 63]);
					Out.push_back(AtB64Chars[(W >> 12) & 63]);
					Out.push_back(AtB64Chars[(W >> 6) & 63]);
					Out.push_back('=');
				}
				return Out;
			}

			int AtB64Value(char C)
			{
				if (C >= 'A' && C <= 'Z') return C - 'A';
				if (C >= 'a' && C <= 'z') return C - 'a' + 26;
				if (C >= '0' && C <= '9') return C - '0' + 52;
				if (C == '+') return 62;
				if (C == '/') return 63;
				return -1;
			}

			/** Strict: length a multiple of 4, padding only at the end, no whitespace (our own encoder never writes any). */
			bool AtB64Decode(const std::string& In, std::vector<uint8_t>& Out)
			{
				Out.clear();
				if (In.size() % 4 != 0) return false;
				Out.reserve(In.size() / 4 * 3);
				for (size_t I = 0; I < In.size(); I += 4)
				{
					const bool bLast = I + 4 == In.size();
					int Q[4];
					int Pad = 0;
					for (int K = 0; K < 4; ++K)
					{
						const char C = In[I + K];
						if (C == '=')
						{
							// '=' may only fill the last one or two places of the final quantum.
							if (!bLast || K < 2) return false;
							Q[K] = 0;
							++Pad;
							continue;
						}
						if (Pad > 0) return false;      // data after padding
						Q[K] = AtB64Value(C);
						if (Q[K] < 0) return false;
					}
					const uint32_t W = (uint32_t(Q[0]) << 18) | (uint32_t(Q[1]) << 12) | (uint32_t(Q[2]) << 6) | uint32_t(Q[3]);
					Out.push_back(static_cast<uint8_t>((W >> 16) & 0xFF));
					if (Pad < 2) Out.push_back(static_cast<uint8_t>((W >> 8) & 0xFF));
					if (Pad < 1) Out.push_back(static_cast<uint8_t>(W & 0xFF));
				}
				return true;
			}

			// --- LEB128 (unsigned) ----------------------------------------------------------------------

			void AtLebPut(std::vector<uint8_t>& Out, uint64_t V)
			{
				do
				{
					uint8_t B = static_cast<uint8_t>(V & 0x7F);
					V >>= 7;
					if (V != 0) B |= 0x80;
					Out.push_back(B);
				} while (V != 0);
			}

			/** False on a truncated number or one wider than 35 bits (no grid has 2^35 texels). */
			bool AtLebGet(const std::vector<uint8_t>& In, size_t& Pos, uint64_t& OutV)
			{
				OutV = 0;
				for (int Shift = 0; Shift < 35; Shift += 7)
				{
					if (Pos >= In.size()) return false;
					const uint8_t B = In[Pos++];
					OutV |= uint64_t(B & 0x7F) << Shift;
					if ((B & 0x80) == 0) return true;
				}
				return false;
			}

			bool AtFail(std::string* OutError, const std::string& Msg)
			{
				if (OutError) *OutError = Msg;
				return false;
			}

			// --- JSON member readers (every member optional; a present one must have the right type) ----

			bool AtNum(const Json& O, const char* Key, double& Out, const std::string& Ctx, std::string* OutError)
			{
				const Json* V = O.Find(Key);
				if (!V) return true;
				if (!V->IsNumber() || !std::isfinite(V->AsNumber())) return AtFail(OutError, Ctx + Key + " must be a number");
				Out = V->AsNumber();
				return true;
			}

			bool AtInt64(const Json& O, const char* Key, int64_t& Out, const std::string& Ctx, std::string* OutError)
			{
				const Json* V = O.Find(Key);
				if (!V) return true;
				if (!V->IsNumber() || !std::isfinite(V->AsNumber())) return AtFail(OutError, Ctx + Key + " must be a number");
				if (std::fabs(V->AsNumber()) > 4.6e18) return AtFail(OutError, Ctx + Key + " is out of range");
				Out = V->AsInt();
				return true;
			}

			bool AtBool(const Json& O, const char* Key, bool& Out, const std::string& Ctx, std::string* OutError)
			{
				const Json* V = O.Find(Key);
				if (!V) return true;
				if (!V->IsBool()) return AtFail(OutError, Ctx + Key + " must be true or false");
				Out = V->AsBool();
				return true;
			}

			bool AtStr(const Json& O, const char* Key, std::string& Out, const std::string& Ctx, std::string* OutError)
			{
				const Json* V = O.Find(Key);
				if (!V) return true;
				if (!V->IsString()) return AtFail(OutError, Ctx + Key + " must be a string");
				Out = V->AsString();
				return true;
			}

			bool AtObj(const Json& O, const char* Key, const Json*& Out, const std::string& Ctx, std::string* OutError)
			{
				Out = O.Find(Key);
				if (!Out) return true;
				if (!Out->IsObject()) return AtFail(OutError, Ctx + Key + " must be an object");
				return true;
			}

			bool AtArr(const Json& O, const char* Key, const Json*& Out, const std::string& Ctx, std::string* OutError)
			{
				Out = O.Find(Key);
				if (!Out) return true;
				if (!Out->IsArray()) return AtFail(OutError, Ctx + Key + " must be an array");
				return true;
			}

			/** An array of exactly N finite numbers. */
			bool AtNumbers(const Json& A, size_t Count, double* Out)
			{
				if (!A.IsArray() || A.Size() != Count) return false;
				for (size_t I = 0; I < Count; ++I)
				{
					const Json& V = A.At(I);
					if (!V.IsNumber() || !std::isfinite(V.AsNumber())) return false;
					Out[I] = V.AsNumber();
				}
				return true;
			}

			// The save's precision, which equality is judged at (see AtlasStateData::operator==).
			constexpr int SaveQuantBits = 4;

			/** A trail coordinate as the blob writes it (0.1 m) and reads it back (float). */
			float AtTrailCoord(float V)
			{
				return static_cast<float>(std::floor(static_cast<double>(V) * 10.0 + 0.5) / 10.0);
			}

			uint8_t AtHeatByte(double Cell)
			{
				return AtByte(AtClamp(Cell, 0.0, 3.98) * 64.0);
			}

			uint8_t AtQuantLevel(uint8_t V, int Levels)
			{
				return static_cast<uint8_t>(AtRoundPos(static_cast<double>(V) * Levels / 255.0));
			}

			Json AtGridJson(const Grid& G)
			{
				Json O = Json::MakeObject();
				O.Set("res", G.Res());
				O.Set("q", SaveQuantBits);
				O.Set("rle", G.Pack(SaveQuantBits));
				return O;
			}

			/** A grid member: res must match this build's (else it is dropped and the default kept), q 1..8, rle a valid Pack. */
			bool AtGridFromJson(const Json& J, const char* Key, int Res, Grid& Out, const std::string& Ctx, std::string* OutError)
			{
				const Json* G = nullptr;
				if (!AtObj(J, Key, G, Ctx, OutError)) return false;
				if (!G) return true;
				const std::string GCtx = Ctx + Key + ".";
				const Json& R = G->Get("res");
				const Json& Q = G->Get("q");
				const Json& Rle = G->Get("rle");
				if (!R.IsNumber()) return AtFail(OutError, GCtx + "res must be a number");
				if (!Q.IsNumber()) return AtFail(OutError, GCtx + "q must be a number");
				if (!Rle.IsString()) return AtFail(OutError, GCtx + "rle must be a string");
				const int64_t Q64 = Q.AsInt();
				if (Q64 < 1 || Q64 > 8) return AtFail(OutError, GCtx + "q must be 1..8");
				// A grid from a build with another resolution is dropped, never rescaled (the caller logs it).
				if (R.AsInt() != Res) return true;
				std::string Err;
				if (!Grid::Unpack(Rle.AsString(), Res, static_cast<int>(Q64), Out, &Err)) return AtFail(OutError, GCtx + "rle: " + Err);
				return true;
			}

			/** The grid as it would read back from the save (each texel on the SaveQuantBits level grid). */
			bool AtGridsEqualAsSaved(const Grid& A, const Grid& B)
			{
				if (A.Res() != B.Res()) return false;
				const int Levels = (1 << SaveQuantBits) - 1;
				const std::vector<uint8_t>& DA = A.Data();
				const std::vector<uint8_t>& DB = B.Data();
				for (size_t I = 0; I < DA.size(); ++I)
					if (AtQuantLevel(DA[I], Levels) != AtQuantLevel(DB[I], Levels)) return false;
				return true;
			}

			/** Decodes one UTF-8 sequence at In[Pos]. False (and Len = 1) on a malformed or truncated one. */
			bool AtUtf8Next(const std::string& In, size_t Pos, uint32_t& OutCp, size_t& OutLen)
			{
				const unsigned char C0 = static_cast<unsigned char>(In[Pos]);
				OutLen = 1;
				if (C0 < 0x80) { OutCp = C0; return true; }
				size_t Need = 0;
				uint32_t Cp = 0, Min = 0;
				if ((C0 & 0xE0) == 0xC0) { Need = 1; Cp = C0 & 0x1F; Min = 0x80; }
				else if ((C0 & 0xF0) == 0xE0) { Need = 2; Cp = C0 & 0x0F; Min = 0x800; }
				else if ((C0 & 0xF8) == 0xF0) { Need = 3; Cp = C0 & 0x07; Min = 0x10000; }
				else return false;
				if (Pos + Need >= In.size()) return false;     // truncated at the end
				for (size_t K = 1; K <= Need; ++K)
				{
					const unsigned char C = static_cast<unsigned char>(In[Pos + K]);
					if ((C & 0xC0) != 0x80) return false;
					Cp = (Cp << 6) | (C & 0x3F);
				}
				// Overlong forms, UTF-16 surrogates and anything past U+10FFFF are not text.
				if (Cp < Min || Cp > 0x10FFFF || (Cp >= 0xD800 && Cp <= 0xDFFF)) return false;
				OutCp = Cp;
				OutLen = Need + 1;
				return true;
			}
		}

		// --- radii and visibility ------------------------------------------------------------------

		double ExploredRadiusM(double AglM)
		{
			const double A = AglM > 0.0 ? AglM : 0.0;
			return AtClamp(350.0 + 1.8 * A, 350.0, 3000.0);
		}

		double SightedRadiusM(double AglM)
		{
			const double A = AglM > 0.0 ? AglM : 0.0;
			return AtClamp(2500.0 + 8.0 * A, 2500.0, 14000.0);
		}

		double VisibilityFactor(double Fog01, double Rain01, double Night01)
		{
			const double F = AtClamp(Fog01, 0.0, 1.0), R = AtClamp(Rain01, 0.0, 1.0), Nt = AtClamp(Night01, 0.0, 1.0);
			return (1.0 - 0.6 * F) * (1.0 - 0.25 * R) * (1.0 - 0.4 * Nt);
		}

		// --- Rect ------------------------------------------------------------------------------------

		void Rect::Add(const Rect& O)
		{
			if (O.IsEmpty()) return;
			if (IsEmpty()) { *this = O; return; }
			X0 = std::min(X0, O.X0);
			Y0 = std::min(Y0, O.Y0);
			X1 = std::max(X1, O.X1);
			Y1 = std::max(Y1, O.Y1);
		}

		Rect Rect::Expanded(int Grow, int Res) const
		{
			if (IsEmpty()) return Rect();
			Rect R;
			R.X0 = AtClampI(X0 - Grow, 0, Res);
			R.Y0 = AtClampI(Y0 - Grow, 0, Res);
			R.X1 = AtClampI(X1 + Grow, 0, Res);
			R.Y1 = AtClampI(Y1 + Grow, 0, Res);
			return R.IsEmpty() ? Rect() : R;
		}

		Rect Rect::Rescaled(int FromRes, int ToRes) const
		{
			if (IsEmpty() || FromRes <= 0 || ToRes <= 0) return Rect();
			// Floor the start, ceil the end: every destination texel the source rectangle overlaps.
			const int64_t F = FromRes, T = ToRes;
			Rect R;
			R.X0 = static_cast<int>((int64_t(X0) * T) / F);
			R.Y0 = static_cast<int>((int64_t(Y0) * T) / F);
			R.X1 = static_cast<int>((int64_t(X1) * T + F - 1) / F);
			R.Y1 = static_cast<int>((int64_t(Y1) * T + F - 1) / F);
			R.X0 = AtClampI(R.X0, 0, ToRes);
			R.Y0 = AtClampI(R.Y0, 0, ToRes);
			R.X1 = AtClampI(R.X1, 0, ToRes);
			R.Y1 = AtClampI(R.Y1, 0, ToRes);
			return R.IsEmpty() ? Rect() : R;
		}

		double ToGrid(double M, int Res)
		{
			return (M + WorldSizeM * 0.5) / WorldSizeM * Res;
		}

		double FromGrid(double G, int Res)
		{
			return G / Res * WorldSizeM - WorldSizeM * 0.5;
		}

		// --- Grid ------------------------------------------------------------------------------------

		void Grid::Reset(int InRes)
		{
			N = InRes > 0 ? InRes : 0;
			V.assign(static_cast<size_t>(N) * N, 0);
		}

		void Grid::Fill(uint8_t Value)
		{
			std::fill(V.begin(), V.end(), Value);
		}

		Rect Grid::StampDisc(double XM, double YM, double RadiusM, uint8_t Peak, double Soft)
		{
			Rect Changed;
			if (N <= 0 || !(RadiusM > 0.0) || Peak == 0) return Changed;
			const double TexelM = WorldSizeM / N;
			const double Gx = ToGrid(XM, N), Gy = ToGrid(YM, N);
			const double Rg = RadiusM / TexelM;
			// Texel i is tested at its centre i + 0.5: the candidates are those with |i + 0.5 - Gx| < Rg.
			const int I0 = std::max(0, static_cast<int>(std::ceil(Gx - Rg - 0.5)));
			const int I1 = std::min(N - 1, static_cast<int>(std::floor(Gx + Rg - 0.5)));
			const int J0 = std::max(0, static_cast<int>(std::ceil(Gy - Rg - 0.5)));
			const int J1 = std::min(N - 1, static_cast<int>(std::floor(Gy + Rg - 0.5)));
			if (I0 > I1 || J0 > J1) return Changed;

			const double SoftC = AtClamp(Soft, 0.0, 1.0);
			const double Inner = (1.0 - SoftC) * RadiusM;
			const double Band = SoftC * RadiusM;
			const double Inner2 = Inner * Inner, R2 = RadiusM * RadiusM;
			int CX0 = INT_MAX, CY0 = INT_MAX, CX1 = INT_MIN, CY1 = INT_MIN;
			// Squared column offsets once per stamp: the inner loop is then a compare and an add.
			std::vector<double> Dx2(static_cast<size_t>(I1 - I0 + 1));
			for (int I = I0; I <= I1; ++I)
			{
				const double Dx = FromGrid(I + 0.5, N) - XM;
				Dx2[static_cast<size_t>(I - I0)] = Dx * Dx;
			}
			for (int J = J0; J <= J1; ++J)
			{
				const double Dy = FromGrid(J + 0.5, N) - YM;
				const double Dy2 = Dy * Dy;
				if (Dy2 >= R2) continue;
				uint8_t* Row = &V[static_cast<size_t>(J) * N];
				for (int I = I0; I <= I1; ++I)
				{
					if (Row[I] >= Peak) continue;      // nothing a stamp of this peak can add
					const double D2 = Dx2[static_cast<size_t>(I - I0)] + Dy2;
					if (D2 >= R2) continue;
					uint8_t Want = Peak;
					if (D2 > Inner2 && Band > 0.0)
					{
						const double D = std::sqrt(D2);
						Want = AtByte(Peak * (1.0 - AtSmooth01((D - Inner) / Band)));
					}
					// Max-blend: a stamp never lowers what he has already seen.
					if (Want <= Row[I]) continue;
					Row[I] = Want;
					CX0 = std::min(CX0, I);
					CX1 = std::max(CX1, I);
					CY0 = std::min(CY0, J);
					CY1 = std::max(CY1, J);
				}
			}
			if (CX0 <= CX1)
			{
				Changed.X0 = CX0;
				Changed.Y0 = CY0;
				Changed.X1 = CX1 + 1;
				Changed.Y1 = CY1 + 1;
			}
			return Changed;
		}

		double Grid::Sample(double XM, double YM) const
		{
			if (N <= 0) return 0.0;
			// Texel centres sit at integer positions in this space.
			const double Gx = AtClamp(ToGrid(XM, N) - 0.5, 0.0, N - 1.0);
			const double Gy = AtClamp(ToGrid(YM, N) - 0.5, 0.0, N - 1.0);
			const int I0 = static_cast<int>(Gx), J0 = static_cast<int>(Gy);
			const int I1 = std::min(I0 + 1, N - 1), J1 = std::min(J0 + 1, N - 1);
			const double Tx = Gx - I0, Ty = Gy - J0;
			const double A = At(I0, J0) + (At(I1, J0) - At(I0, J0)) * Tx;
			const double B = At(I0, J1) + (At(I1, J1) - At(I0, J1)) * Tx;
			return A + (B - A) * Ty;
		}

		size_t Grid::CountAtLeast(uint8_t Threshold, const std::vector<uint8_t>* Mask) const
		{
			size_t Count = 0;
			const bool bMask = Mask && Mask->size() == V.size();
			if (Mask && !bMask) return 0;     // a mask for another resolution counts nothing (never a wrong number)
			for (size_t I = 0; I < V.size(); ++I)
				if (V[I] >= Threshold && (!bMask || (*Mask)[I] != 0)) ++Count;
			return Count;
		}

		std::string Grid::Pack(int QuantBits) const
		{
			const int Q = AtClampI(QuantBits, 1, 8);
			const int Levels = (1 << Q) - 1;
			std::vector<uint8_t> Bytes;
			Bytes.reserve(64);
			size_t I = 0;
			while (I < V.size())
			{
				const uint8_t L = AtQuantLevel(V[I], Levels);
				size_t Run = 1;
				while (I + Run < V.size() && AtQuantLevel(V[I + Run], Levels) == L) ++Run;
				AtLebPut(Bytes, Run);
				Bytes.push_back(L);
				I += Run;
			}
			return AtB64Encode(Bytes);
		}

		bool Grid::Unpack(const std::string& Packed, int Res, int QuantBits, Grid& Out, std::string* OutError)
		{
			if (Res <= 0) return AtFail(OutError, "resolution must be positive");
			if (QuantBits < 1 || QuantBits > 8) return AtFail(OutError, "quantisation must be 1..8 bits");
			std::vector<uint8_t> Bytes;
			if (!AtB64Decode(Packed, Bytes)) return AtFail(OutError, "bad Base64");
			const int Levels = (1 << QuantBits) - 1;
			const size_t Total = static_cast<size_t>(Res) * Res;
			// Built aside so a failure leaves Out untouched.
			std::vector<uint8_t> Values;
			Values.reserve(Total);
			size_t Pos = 0;
			while (Pos < Bytes.size())
			{
				uint64_t Run = 0;
				if (!AtLebGet(Bytes, Pos, Run)) return AtFail(OutError, "truncated run length");
				if (Run == 0) return AtFail(OutError, "empty run");
				if (Pos >= Bytes.size()) return AtFail(OutError, "a run without its level");
				const uint8_t L = Bytes[Pos++];
				if (L > Levels) return AtFail(OutError, "level out of range");
				if (Run > Total - Values.size()) return AtFail(OutError, "a run past the end of the grid");
				const uint8_t Value = static_cast<uint8_t>(AtRoundPos(static_cast<double>(L) * 255.0 / Levels));
				Values.insert(Values.end(), static_cast<size_t>(Run), Value);
			}
			if (Values.size() != Total) return AtFail(OutError, "short grid");
			Out.N = Res;
			Out.V.swap(Values);
			return true;
		}

		// --- veil and charted ----------------------------------------------------------------------------

		Rect ComposeVeil(const Grid& Explored, const Grid& Sighted, const Rect& Changed, bool bCharcoal, uint8_t* Out, int Stride)
		{
			const int Res = Explored.Res();
			if (!Out || Res <= 0) return Rect();
			const Rect R = Changed.Expanded(1, Res);
			if (R.IsEmpty()) return R;
			const int RW = R.Width(), RH = R.Height();
			const int PW = RW + 2, PH = RH + 2;
			const int SRes = Sighted.Res();
			const bool bUseSighted = !bCharcoal && SRes > 0;

			// This runs four times a second over the changed rectangle (often ~150x75 texels at cruise),
			// so: the raw alpha once into a padded buffer whose border holds the clamped edge texels, then
			// a separable 3x3 box (row sums, then column sums of those).
			std::vector<int> Cols(static_cast<size_t>(PW)), SCols(static_cast<size_t>(PW));
			for (int P = 0; P < PW; ++P)
			{
				Cols[P] = AtClampI(R.X0 - 1 + P, 0, Res - 1);
				SCols[P] = bUseSighted ? std::min(SRes - 1, static_cast<int>((int64_t(Cols[P]) * SRes) / Res)) : 0;
			}
			uint8_t SightLut[256];
			for (int K = 0; K < 256; ++K) SightLut[K] = static_cast<uint8_t>(std::min(255, AtRoundPos(SightedVeilWeight * K)));

			std::vector<uint8_t> Raw(static_cast<size_t>(PW) * PH);
			for (int Q = 0; Q < PH; ++Q)
			{
				const int J = AtClampI(R.Y0 - 1 + Q, 0, Res - 1);
				const uint8_t* ERow = &Explored.Data()[static_cast<size_t>(J) * Res];
				uint8_t* Dst = &Raw[static_cast<size_t>(Q) * PW];
				if (bUseSighted)
				{
					const int SJ = std::min(SRes - 1, static_cast<int>((int64_t(J) * SRes) / Res));
					const uint8_t* SRow = &Sighted.Data()[static_cast<size_t>(SJ) * SRes];
					for (int P = 0; P < PW; ++P)
					{
						const uint8_t E = ERow[Cols[P]], Sg = SightLut[SRow[SCols[P]]];
						Dst[P] = static_cast<uint8_t>(255 - (E > Sg ? E : Sg));
					}
				}
				else
				{
					for (int P = 0; P < PW; ++P) Dst[P] = static_cast<uint8_t>(255 - ERow[Cols[P]]);
				}
			}

			std::vector<uint16_t> HSum(static_cast<size_t>(RW) * PH);
			for (int Q = 0; Q < PH; ++Q)
			{
				const uint8_t* Src = &Raw[static_cast<size_t>(Q) * PW];
				uint16_t* Dst = &HSum[static_cast<size_t>(Q) * RW];
				for (int I = 0; I < RW; ++I) Dst[I] = static_cast<uint16_t>(Src[I] + Src[I + 1] + Src[I + 2]);
			}
			for (int Q = 0; Q < RH; ++Q)
			{
				const uint16_t* A0 = &HSum[static_cast<size_t>(Q) * RW];
				const uint16_t* A1 = A0 + RW;
				const uint16_t* A2 = A1 + RW;
				uint8_t* Row = Out + static_cast<size_t>(R.Y0 + Q) * Stride + R.X0;
				for (int I = 0; I < RW; ++I) Row[I] = static_cast<uint8_t>((A0[I] + A1[I] + A2[I] + 4) / 9);
			}
			return R;
		}

		double ChartedFraction(const Grid& Explored, const std::vector<uint8_t>& LandMask)
		{
			if (LandMask.size() != Explored.Data().size()) return 0.0;
			size_t Land = 0;
			for (uint8_t M : LandMask) Land += M != 0 ? 1 : 0;
			if (Land == 0) return 0.0;
			return static_cast<double>(Explored.CountAtLeast(128, &LandMask)) / static_cast<double>(Land);
		}

		// --- DiscoverySet ----------------------------------------------------------------------------------

		bool DiscoverySet::Sight(const std::string& Id)
		{
			if (Id.empty()) return false;
			PlaceSeen& P = Map[Id];
			if (P.State != Seen::None) return false;
			P.State = Seen::Sighted;
			return true;
		}

		bool DiscoverySet::Discover(const std::string& Id, int64_t Day)
		{
			if (Id.empty()) return false;
			PlaceSeen& P = Map[Id];
			if (P.State == Seen::Discovered) return false;
			P.State = Seen::Discovered;
			P.Day = Day;
			return true;
		}

		Seen DiscoverySet::StateOf(const std::string& Id) const
		{
			const auto It = Map.find(Id);
			return It == Map.end() ? Seen::None : It->second.State;
		}

		size_t DiscoverySet::Count(Seen AtLeast) const
		{
			size_t C = 0;
			for (const auto& It : Map)
				if (static_cast<uint8_t>(It.second.State) >= static_cast<uint8_t>(AtLeast)) ++C;
			return C;
		}

		// --- Trail -------------------------------------------------------------------------------------------

		bool Trail::Offer(double XM, double YM, double T)
		{
			const TrailPoint P{ static_cast<float>(XM), static_cast<float>(YM), T };
			if (!Ring.empty())
			{
				const TrailPoint& Last = Ring.size() < static_cast<size_t>(MaxTrail) ? Ring.back() : Ring[(Head + MaxTrail - 1) % MaxTrail];
				// A millisecond of slack: the caller's 2 s clock and the playtime clock accumulate float
				// frame times separately and can disagree in the last bits.
				if (T - Last.T < TrailEveryS - 1e-3) return false;
				const double Dx = static_cast<double>(P.X) - Last.X, Dy = static_cast<double>(P.Y) - Last.Y;
				if (Dx * Dx + Dy * Dy < TrailMinStepM * TrailMinStepM) return false;
			}
			if (Ring.size() < static_cast<size_t>(MaxTrail))
			{
				Ring.push_back(P);
			}
			else
			{
				Ring[Head] = P;
				Head = (Head + 1) % MaxTrail;
			}
			return true;
		}

		std::vector<TrailPoint> Trail::Points() const
		{
			if (Ring.size() < static_cast<size_t>(MaxTrail)) return Ring;
			std::vector<TrailPoint> Out;
			Out.reserve(Ring.size());
			for (size_t I = 0; I < Ring.size(); ++I) Out.push_back(Ring[(Head + I) % Ring.size()]);
			return Out;
		}

		double Trail::AlphaForAge(double AgeS)
		{
			const double Span = MaxTrail * TrailEveryS;
			if (!(AgeS > 0.0)) return 1.0;
			if (AgeS >= Span) return 0.15;
			return 1.0 - 0.85 * (AgeS / Span);
		}

		void Trail::Assign(const std::vector<TrailPoint>& OldestFirst)
		{
			const size_t Keep = std::min(OldestFirst.size(), static_cast<size_t>(MaxTrail));
			Ring.assign(OldestFirst.end() - static_cast<std::ptrdiff_t>(Keep), OldestFirst.end());
			// Oldest first at index 0, so a full ring's Head (the oldest) is 0.
			Head = 0;
		}

		// --- pins ----------------------------------------------------------------------------------------------

		const char* PinShapeName(PinShape S)
		{
			switch (S)
			{
			case PinShape::Stone: return "stone";
			case PinShape::Eye: return "eye";
			case PinShape::Knot: return "knot";
			case PinShape::Flame: return "flame";
			case PinShape::Tree: return "tree";
			case PinShape::Wave: return "wave";
			case PinShape::Question: return "question";
			case PinShape::Cross: return "cross";
			default: return "stone";
			}
		}

		const char* PinInkName(PinInk I)
		{
			switch (I)
			{
			case PinInk::Ink: return "ink";
			case PinInk::Woad: return "woad";
			case PinInk::Madder: return "madder";
			case PinInk::Ochre: return "ochre";
			default: return "ink";
			}
		}

		bool PinShapeFromName(const std::string& Name, PinShape& Out)
		{
			for (int I = 0; I < static_cast<int>(PinShape::Count); ++I)
				if (Name == PinShapeName(static_cast<PinShape>(I))) { Out = static_cast<PinShape>(I); return true; }
			return false;
		}

		bool PinInkFromName(const std::string& Name, PinInk& Out)
		{
			for (int I = 0; I < static_cast<int>(PinInk::Count); ++I)
				if (Name == PinInkName(static_cast<PinInk>(I))) { Out = static_cast<PinInk>(I); return true; }
			return false;
		}

		std::string ClampLabel(const std::string& Utf8, int MaxChars)
		{
			std::string Out;
			Out.reserve(std::min(Utf8.size(), static_cast<size_t>(MaxChars > 0 ? MaxChars : 0) * 4));
			int Count = 0;
			size_t Pos = 0;
			while (Pos < Utf8.size() && Count < MaxChars)
			{
				uint32_t Cp = 0;
				size_t Len = 1;
				const bool bOk = AtUtf8Next(Utf8, Pos, Cp, Len);
				// Malformed bytes and control characters (C0, DEL, C1) are dropped: a label is one line of text.
				if (bOk && !(Cp < 0x20 || (Cp >= 0x7F && Cp <= 0x9F)))
				{
					Out.append(Utf8, Pos, Len);
					++Count;
				}
				Pos += Len;
			}
			return Out;
		}

		int PinBook::Add(double XM, double YM, PinShape Shape, PinInk Ink, const std::string& Label)
		{
			if (Pins.size() >= static_cast<size_t>(MaxPins)) return 0;
			Pin P;
			P.Id = NextId++;
			P.X = XM;
			P.Y = YM;
			P.Shape = Shape;
			P.Ink = Ink;
			P.Label = ClampLabel(Label);
			Pins.push_back(P);
			return P.Id;
		}

		bool PinBook::Remove(int Id)
		{
			for (size_t I = 0; I < Pins.size(); ++I)
				if (Pins[I].Id == Id)
				{
					Pins.erase(Pins.begin() + static_cast<std::ptrdiff_t>(I));
					return true;
				}
			return false;
		}

		bool PinBook::SetLabel(int Id, const std::string& Label)
		{
			for (Pin& P : Pins)
				if (P.Id == Id)
				{
					P.Label = ClampLabel(Label);
					return true;
				}
			return false;
		}

		const Pin* PinBook::Find(int Id) const
		{
			for (const Pin& P : Pins)
				if (P.Id == Id) return &P;
			return nullptr;
		}

		const Pin* PinBook::Nearest(double XM, double YM, double MaxM) const
		{
			const Pin* Best = nullptr;
			double BestD2 = MaxM * MaxM;
			for (const Pin& P : Pins)
			{
				const double D2 = (P.X - XM) * (P.X - XM) + (P.Y - YM) * (P.Y - YM);
				if (D2 <= BestD2)
				{
					BestD2 = D2;
					Best = &P;
				}
			}
			return Best;
		}

		void PinBook::Assign(const std::vector<Pin>& In, int InNextId)
		{
			Pins.clear();
			int MaxId = 0;
			for (const Pin& P : In)
			{
				if (Pins.size() >= static_cast<size_t>(MaxPins)) break;
				// Ids are what a track refers to: a non-positive or repeated one cannot be addressed.
				if (P.Id <= 0 || Find(P.Id)) continue;
				Pin C = P;
				C.Label = ClampLabel(P.Label);
				Pins.push_back(C);
				MaxId = std::max(MaxId, P.Id);
			}
			NextId = std::max(std::max(InNextId, 1), MaxId + 1);
		}

		// --- track -----------------------------------------------------------------------------------------------

		const char* TrackKindName(TrackKind K)
		{
			switch (K)
			{
			case TrackKind::Pin: return "pin";
			case TrackKind::Place: return "place";
			case TrackKind::Story: return "story";
			default: return "none";
			}
		}

		bool TrackKindFromName(const std::string& Name, TrackKind& Out)
		{
			const TrackKind All[] = { TrackKind::None, TrackKind::Pin, TrackKind::Place, TrackKind::Story };
			for (TrackKind K : All)
				if (Name == TrackKindName(K)) { Out = K; return true; }
			return false;
		}

		bool StoryMayRetake(const Track& Current, double NowPlaytimeS)
		{
			if (Current.Kind == TrackKind::None) return true;
			if (Current.SetAtS < 0.0) return true;      // the story set it
			return NowPlaytimeS - Current.SetAtS >= TrackHoldS;
		}

		// --- heat --------------------------------------------------------------------------------------------------

		void HeatGrid::Clear()
		{
			Cells.assign(static_cast<size_t>(HeatRes) * HeatRes, 0.f);
			HeldMap.clear();
		}

		void HeatGrid::Add(double XM, double YM, double Amount)
		{
			if (!(Amount > 0.0) || !std::isfinite(XM) || !std::isfinite(YM)) return;
			const double Gx = ToGrid(XM, HeatRes) - 0.5, Gy = ToGrid(YM, HeatRes) - 0.5;
			const int I0 = static_cast<int>(std::floor(Gx)), J0 = static_cast<int>(std::floor(Gy));
			const double Tx = Gx - I0, Ty = Gy - J0;
			const struct { int Di, Dj; double W; } Parts[4] =
			{
				{ 0, 0, (1.0 - Tx) * (1.0 - Ty) }, { 1, 0, Tx * (1.0 - Ty) }, { 0, 1, (1.0 - Tx) * Ty }, { 1, 1, Tx * Ty }
			};
			for (const auto& P : Parts)
			{
				if (P.W <= 0.0) continue;
				// Past the edge, the share lands on the edge cell (nothing he saw is lost off the sheet).
				const int I = AtClampI(I0 + P.Di, 0, HeatRes - 1), J = AtClampI(J0 + P.Dj, 0, HeatRes - 1);
				float& C = Cells[static_cast<size_t>(J) * HeatRes + I];
				C = static_cast<float>(std::min(3.0, static_cast<double>(C) + Amount * P.W));
			}
		}

		void HeatGrid::Hold(const std::string& Id, double XM, double YM, double Level)
		{
			if (Id.empty()) return;
			Held H;
			H.X = XM;
			H.Y = YM;
			H.Level = Level;
			HeldMap[Id] = H;
		}

		void HeatGrid::Release(const std::string& Id)
		{
			HeldMap.erase(Id);
		}

		void HeatGrid::Decay(double GameHours)
		{
			if (!(GameHours > 0.0)) return;
			const double F = std::pow(0.5, GameHours / HeatHalfLifeHours);
			for (float& C : Cells) C = static_cast<float>(C * F);
		}

		double HeatGrid::At(double XM, double YM) const
		{
			const double Gx = AtClamp(ToGrid(XM, HeatRes) - 0.5, 0.0, HeatRes - 1.0);
			const double Gy = AtClamp(ToGrid(YM, HeatRes) - 0.5, 0.0, HeatRes - 1.0);
			const int I0 = static_cast<int>(Gx), J0 = static_cast<int>(Gy);
			const int I1 = std::min(I0 + 1, HeatRes - 1), J1 = std::min(J0 + 1, HeatRes - 1);
			const double Tx = Gx - I0, Ty = Gy - J0;
			const double A = Cell(I0, J0) + (Cell(I1, J0) - Cell(I0, J0)) * Tx;
			const double B = Cell(I0, J1) + (Cell(I1, J1) - Cell(I0, J1)) * Tx;
			double H = A + (B - A) * Ty;
			// A held source is a floor: its full level within one cell, falling linearly to 0 at 1.5 cells.
			const double CellM = WorldSizeM / HeatRes;
			for (const auto& It : HeldMap)
			{
				const double Dx = It.second.X - XM, Dy = It.second.Y - YM;
				const double D = std::sqrt(Dx * Dx + Dy * Dy) / CellM;
				if (D >= 1.5) continue;
				const double L = D <= 1.0 ? It.second.Level : It.second.Level * (1.5 - D) / 0.5;
				H = std::max(H, L);
			}
			return H;
		}

		int HeatGrid::LevelOf(double Heat)
		{
			if (!(Heat >= 0.15)) return 0;
			if (Heat < 0.5) return 1;
			if (Heat < 1.0) return 2;
			return 3;
		}

		void HeatGrid::Assign(const std::vector<float>& InCells, const std::map<std::string, Held>& InHeld)
		{
			if (InCells.size() == static_cast<size_t>(HeatRes) * HeatRes)
			{
				Cells = InCells;
				for (float& C : Cells) C = std::isfinite(C) ? static_cast<float>(AtClamp(C, 0.0, 3.0)) : 0.f;
			}
			HeldMap = InHeld;
		}

		bool HeatGrid::operator==(const HeatGrid& O) const
		{
			if (Cells.size() != O.Cells.size() || HeldMap != O.HeldMap) return false;
			for (size_t I = 0; I < Cells.size(); ++I)
				if (AtHeatByte(Cells[I]) != AtHeatByte(O.Cells[I])) return false;
			return true;
		}

		// --- the blob ----------------------------------------------------------------------------------------------

		Json AtlasStateData::ToJson() const
		{
			Json J = Json::MakeObject();
			J.Set("explored", AtGridJson(Explored));
			J.Set("sighted", AtGridJson(Sighted));

			Json P = Json::MakeObject();
			for (const auto& It : Places.All())
			{
				Json E = Json::MakeArray();
				E.Push(static_cast<int>(It.second.State));
				E.Push(It.second.Day);
				P.Set(It.first, E);
			}
			J.Set("places", P);

			Json T = Json::MakeArray();
			for (const TrailPoint& Pt : Breadcrumbs.Points())
			{
				Json E = Json::MakeArray();
				E.Push(static_cast<double>(AtTrailCoord(Pt.X)));
				E.Push(static_cast<double>(AtTrailCoord(Pt.Y)));
				E.Push(Pt.T);
				T.Push(E);
			}
			J.Set("trail", T);

			Json Pn = Json::MakeObject();
			Pn.Set("next", Pins.GetNextId());
			Json L = Json::MakeArray();
			for (const Pin& Pp : Pins.All())
			{
				Json E = Json::MakeObject();
				E.Set("id", Pp.Id);
				E.Set("x", Pp.X);
				E.Set("y", Pp.Y);
				E.Set("shape", PinShapeName(Pp.Shape));
				E.Set("ink", PinInkName(Pp.Ink));
				E.Set("label", Pp.Label);
				L.Push(E);
			}
			Pn.Set("list", L);
			J.Set("pins", Pn);

			Json Tr = Json::MakeObject();
			Tr.Set("kind", TrackKindName(Tracked.Kind));
			Tr.Set("id", Tracked.Id);
			Tr.Set("x", Tracked.X);
			Tr.Set("y", Tracked.Y);
			Tr.Set("at", Tracked.SetAtS);
			J.Set("track", Tr);

			Json H = Json::MakeObject();
			std::vector<uint8_t> Q(Heat.CellsData().size());
			for (size_t I = 0; I < Q.size(); ++I) Q[I] = AtHeatByte(Heat.CellsData()[I]);
			H.Set("q", AtB64Encode(Q));
			Json Hd = Json::MakeObject();
			for (const auto& It : Heat.HeldSources())
			{
				Json E = Json::MakeArray();
				E.Push(It.second.X);
				E.Push(It.second.Y);
				E.Push(It.second.Level);
				Hd.Set(It.first, E);
			}
			H.Set("held", Hd);
			J.Set("heat", H);

			J.Set("inked", bInked);
			J.Set("inkedDay", InkedDay);
			J.Set("inkReveal", bInkRevealPending);
			return J;
		}

		bool AtlasStateData::FromJson(const Json& J, AtlasStateData& Out, std::string* OutError)
		{
			if (!J.IsObject()) return AtFail(OutError, "Atlas: not an object");
			AtlasStateData D;
			const std::string Ctx = "Atlas.";

			if (!AtGridFromJson(J, "explored", ExploredRes, D.Explored, Ctx, OutError)) return false;
			if (!AtGridFromJson(J, "sighted", SightedRes, D.Sighted, Ctx, OutError)) return false;

			const Json* P = nullptr;
			if (!AtObj(J, "places", P, Ctx, OutError)) return false;
			if (P)
			{
				std::map<std::string, PlaceSeen> Seens;
				for (size_t I = 0; I < P->Size(); ++I)
				{
					const std::string& Id = P->KeyAt(I);
					double V[2] = { 0.0, 0.0 };
					if (!AtNumbers(P->ValueAt(I), 2, V)) return AtFail(OutError, Ctx + "places." + Id + " must be [state, day]");
					const int64_t S = static_cast<int64_t>(std::floor(V[0] + 0.5));
					if (S < 0 || S > static_cast<int64_t>(Seen::Discovered)) return AtFail(OutError, Ctx + "places." + Id + ": state must be 0..2");
					if (S == 0) continue;            // None is the absence of an entry
					if (std::fabs(V[1]) > 4.6e18) return AtFail(OutError, Ctx + "places." + Id + ": day is out of range");
					if (S == static_cast<int64_t>(Seen::Sighted)) D.Places.Sight(Id);
					else D.Places.Discover(Id, static_cast<int64_t>(std::floor(V[1] + 0.5)));
				}
			}

			const Json* T = nullptr;
			if (!AtArr(J, "trail", T, Ctx, OutError)) return false;
			if (T)
			{
				std::vector<TrailPoint> Pts;
				Pts.reserve(T->Size());
				for (size_t I = 0; I < T->Size(); ++I)
				{
					double V[3] = { 0.0, 0.0, 0.0 };
					if (!AtNumbers(T->At(I), 3, V)) return AtFail(OutError, Ctx + "trail[" + std::to_string(I) + "] must be [x, y, t]");
					Pts.push_back(TrailPoint{ static_cast<float>(V[0]), static_cast<float>(V[1]), V[2] });
				}
				D.Breadcrumbs.Assign(Pts);
			}

			const Json* Pn = nullptr;
			if (!AtObj(J, "pins", Pn, Ctx, OutError)) return false;
			if (Pn)
			{
				const std::string PCtx = Ctx + "pins.";
				int64_t Next = 1;
				if (!AtInt64(*Pn, "next", Next, PCtx, OutError)) return false;
				if (Next < 1 || Next > INT_MAX) return AtFail(OutError, PCtx + "next is out of range");
				const Json* L = nullptr;
				if (!AtArr(*Pn, "list", L, PCtx, OutError)) return false;
				std::vector<Pin> List;
				if (L)
				{
					for (size_t I = 0; I < L->Size(); ++I)
					{
						const Json& E = L->At(I);
						const std::string ECtx = PCtx + "list[" + std::to_string(I) + "].";
						if (!E.IsObject()) return AtFail(OutError, ECtx.substr(0, ECtx.size() - 1) + " must be an object");
						Pin Pp;
						int64_t Id = 0;
						if (!E.Has("id")) return AtFail(OutError, ECtx + "id is missing");
						if (!AtInt64(E, "id", Id, ECtx, OutError)) return false;
						if (Id < 1 || Id > INT_MAX) return AtFail(OutError, ECtx + "id is out of range");
						Pp.Id = static_cast<int>(Id);
						if (!AtNum(E, "x", Pp.X, ECtx, OutError)) return false;
						if (!AtNum(E, "y", Pp.Y, ECtx, OutError)) return false;
						std::string Shape = PinShapeName(PinShape::Stone), Ink = PinInkName(PinInk::Ink);
						if (!AtStr(E, "shape", Shape, ECtx, OutError)) return false;
						if (!AtStr(E, "ink", Ink, ECtx, OutError)) return false;
						if (!PinShapeFromName(Shape, Pp.Shape)) return AtFail(OutError, ECtx + "shape '" + Shape + "' is unknown");
						if (!PinInkFromName(Ink, Pp.Ink)) return AtFail(OutError, ECtx + "ink '" + Ink + "' is unknown");
						if (!AtStr(E, "label", Pp.Label, ECtx, OutError)) return false;
						List.push_back(Pp);
					}
				}
				D.Pins.Assign(List, static_cast<int>(Next));
			}

			const Json* Tr = nullptr;
			if (!AtObj(J, "track", Tr, Ctx, OutError)) return false;
			if (Tr)
			{
				const std::string TCtx = Ctx + "track.";
				std::string Kind = TrackKindName(TrackKind::None);
				if (!AtStr(*Tr, "kind", Kind, TCtx, OutError)) return false;
				if (!TrackKindFromName(Kind, D.Tracked.Kind)) return AtFail(OutError, TCtx + "kind '" + Kind + "' is unknown");
				if (!AtStr(*Tr, "id", D.Tracked.Id, TCtx, OutError)) return false;
				if (!AtNum(*Tr, "x", D.Tracked.X, TCtx, OutError)) return false;
				if (!AtNum(*Tr, "y", D.Tracked.Y, TCtx, OutError)) return false;
				if (!AtNum(*Tr, "at", D.Tracked.SetAtS, TCtx, OutError)) return false;
			}

			const Json* H = nullptr;
			if (!AtObj(J, "heat", H, Ctx, OutError)) return false;
			if (H)
			{
				const std::string HCtx = Ctx + "heat.";
				std::vector<float> Cells(static_cast<size_t>(HeatRes) * HeatRes, 0.f);
				std::string Q;
				if (!AtStr(*H, "q", Q, HCtx, OutError)) return false;
				if (H->Has("q"))
				{
					std::vector<uint8_t> Bytes;
					if (!AtB64Decode(Q, Bytes)) return AtFail(OutError, HCtx + "q: bad Base64");
					if (Bytes.size() != Cells.size()) return AtFail(OutError, HCtx + "q must hold " + std::to_string(Cells.size()) + " cells");
					for (size_t I = 0; I < Cells.size(); ++I) Cells[I] = static_cast<float>(Bytes[I] / 64.0);
				}
				const Json* Hd = nullptr;
				if (!AtObj(*H, "held", Hd, HCtx, OutError)) return false;
				std::map<std::string, HeatGrid::Held> Held;
				if (Hd)
				{
					for (size_t I = 0; I < Hd->Size(); ++I)
					{
						double V[3] = { 0.0, 0.0, 0.0 };
						if (!AtNumbers(Hd->ValueAt(I), 3, V)) return AtFail(OutError, HCtx + "held." + Hd->KeyAt(I) + " must be [x, y, level]");
						HeatGrid::Held E;
						E.X = V[0];
						E.Y = V[1];
						E.Level = V[2];
						Held[Hd->KeyAt(I)] = E;
					}
				}
				D.Heat.Assign(Cells, Held);
			}

			if (!AtBool(J, "inked", D.bInked, Ctx, OutError)) return false;
			if (!AtInt64(J, "inkedDay", D.InkedDay, Ctx, OutError)) return false;
			if (!AtBool(J, "inkReveal", D.bInkRevealPending, Ctx, OutError)) return false;

			Out = D;
			return true;
		}

		bool AtlasStateData::operator==(const AtlasStateData& O) const
		{
			// Equal AS SAVED, like HeatGrid's ==: the grids at the blob's 4-bit levels, the trail at its
			// 0.1 m, the heat at 1/64. So "state before a save == state after loading it" holds for a
			// live state, which is what the round-trip tests ask (IMPL_M3 §7.4-7.5).
			if (!AtGridsEqualAsSaved(Explored, O.Explored) || !AtGridsEqualAsSaved(Sighted, O.Sighted)) return false;
			if (!(Places == O.Places) || !(Pins == O.Pins) || !(Tracked == O.Tracked) || !(Heat == O.Heat)) return false;
			if (bInked != O.bInked || InkedDay != O.InkedDay || bInkRevealPending != O.bInkRevealPending) return false;
			const std::vector<TrailPoint> A = Breadcrumbs.Points(), B = O.Breadcrumbs.Points();
			if (A.size() != B.size()) return false;
			for (size_t I = 0; I < A.size(); ++I)
				if (AtTrailCoord(A[I].X) != AtTrailCoord(B[I].X) || AtTrailCoord(A[I].Y) != AtTrailCoord(B[I].Y) || A[I].T != B[I].T) return false;
			return true;
		}

		// --- steps -------------------------------------------------------------------------------------------------

		Rect StampView(AtlasStateData& S, double XM, double YM, double AglM, double Visibility)
		{
			const double Vis = AtClamp(Visibility, 0.0, 1.0);
			Rect R = S.Explored.StampDisc(XM, YM, ExploredRadiusM(AglM) * Vis, 255);
			const Rect RS = S.Sighted.StampDisc(XM, YM, SightedRadiusM(AglM) * Vis, SightedPeak);
			R.Add(RS.Rescaled(S.Sighted.Res(), S.Explored.Res()));
			return R;
		}

		Rect RevealViewpoint(AtlasStateData& S, double XM, double YM)
		{
			Rect R = S.Explored.StampDisc(XM, YM, ViewpointRevealM, ViewpointExplored);
			const Rect RS = S.Sighted.StampDisc(XM, YM, ViewpointRevealM, 255);
			R.Add(RS.Rescaled(S.Sighted.Res(), S.Explored.Res()));
			return R;
		}

		Rect RevealAll(AtlasStateData& S)
		{
			S.Explored.Fill(255);
			S.Sighted.Fill(255);
			Rect R;
			R.X1 = S.Explored.Res();
			R.Y1 = S.Explored.Res();
			return R;
		}
	}
}
