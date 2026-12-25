#include "Core/DragonTerrainPatch.h"
#include "DragonCompiler.h"

#include "Core/DragonJson.h"

#include <cmath>
#include <cstdio>

// Tier 2's analytic terrain edits (IMPL_M3 §6.4.2). Every formula here has a line-for-line twin in
// Tools/WorldBake/terrain_patch.py; Tests/Core/test_terrain_patch.cpp holds the two to 1e-6 on the
// cases that script writes. Keep the operation order the same in both when editing either.

namespace DragonCore
{
	namespace TerrainPatch
	{
		namespace
		{
			/** smoothstep(0, 1, T) on the clamped parameter: 0 at the shape's edge, 1 at the blend's end. */
			double PatchSmooth01(double T)
			{
				if (T <= 0.0) return 0.0;
				if (T >= 1.0) return 1.0;
				return T * T * (3.0 - 2.0 * T);
			}

			/**
			 * The blend weight at a distance D outside the shape (0 inside it). A zero blend is a hard edge:
			 * the op owns everything inside and nothing outside.
			 */
			double PatchWeight(double D, double Blend)
			{
				if (!(Blend > 0.0)) return D > 0.0 ? 1.0 : 0.0;
				return PatchSmooth01(D / Blend);
			}

			/** Distance from (X, Z) to the segment A-B (a degenerate segment is a point). */
			double PatchSegDist(double X, double Z, double AX, double AZ, double BX, double BZ)
			{
				const double VX = BX - AX, VZ = BZ - AZ;
				const double L2 = VX * VX + VZ * VZ;
				double T = 0.0;
				if (L2 > 1e-12)
				{
					T = ((X - AX) * VX + (Z - AZ) * VZ) / L2;
					T = T < 0.0 ? 0.0 : (T > 1.0 ? 1.0 : T);
				}
				const double DX = X - (AX + T * VX), DZ = Z - (AZ + T * VZ);
				return std::sqrt(DX * DX + DZ * DZ);
			}

			/** How far past its shape an op still changes anything (metres). */
			double PatchReach(const Op& O)
			{
				return O.Blend > 0.0 ? O.Blend : 0.0;
			}

			/** The op's axis-aligned box (web x/z) of everything it can touch. */
			void PatchOpBounds(const Op& O, double& MinX, double& MinZ, double& MaxX, double& MaxZ)
			{
				const double Reach = PatchReach(O);
				switch (O.Kind)
				{
				case OpKind::LowerDisc:
					MinX = O.X - O.R - Reach; MaxX = O.X + O.R + Reach;
					MinZ = O.Z - O.R - Reach; MaxZ = O.Z + O.R + Reach;
					break;
				case OpKind::LowerCapsule:
					MinX = (O.X < O.BX ? O.X : O.BX) - O.R - Reach; MaxX = (O.X > O.BX ? O.X : O.BX) + O.R + Reach;
					MinZ = (O.Z < O.BZ ? O.Z : O.BZ) - O.R - Reach; MaxZ = (O.Z > O.BZ ? O.Z : O.BZ) + O.R + Reach;
					break;
				case OpKind::FlattenRect:
				{
					// The yawed rectangle's own box: |cos| hx + |sin| hz across x, |sin| hx + |cos| hz across z.
					const double C = std::fabs(std::cos(O.YawRad)), S = std::fabs(std::sin(O.YawRad));
					const double EX = C * O.HX + S * O.HZ + Reach, EZ = S * O.HX + C * O.HZ + Reach;
					MinX = O.X - EX; MaxX = O.X + EX;
					MinZ = O.Z - EZ; MaxZ = O.Z + EZ;
					break;
				}
				}
			}

			/** The union of every op's box; false for an empty patch. */
			bool PatchBounds(const Patch& P, double& MinX, double& MinZ, double& MaxX, double& MaxZ)
			{
				if (P.Ops.empty()) return false;
				for (size_t i = 0; i < P.Ops.size(); ++i)
				{
					double A, B, C, D;
					PatchOpBounds(P.Ops[i], A, B, C, D);
					if (i == 0 || A < MinX) MinX = A;
					if (i == 0 || B < MinZ) MinZ = B;
					if (i == 0 || C > MaxX) MaxX = C;
					if (i == 0 || D > MaxZ) MaxZ = D;
				}
				return true;
			}

			/** One op at one point: H unchanged (exactly) wherever the op does not reach. */
			double PatchApplyOp(const Op& O, double X, double Z, double H)
			{
				const double Reach = PatchReach(O);
				switch (O.Kind)
				{
				case OpKind::LowerDisc:
				case OpKind::LowerCapsule:
				{
					double D;
					if (O.Kind == OpKind::LowerDisc)
					{
						const double DX = X - O.X, DZ = Z - O.Z;
						D = std::sqrt(DX * DX + DZ * DZ) - O.R;
					}
					else D = PatchSegDist(X, Z, O.X, O.Z, O.BX, O.BZ) - O.R;
					if (D >= Reach && (Reach > 0.0 || D > 0.0)) return H;
					if (H <= O.To) return H;   // lowering ops never raise the ground
					const double S = PatchWeight(D < 0.0 ? 0.0 : D, O.Blend);
					const double L = O.To + (H - O.To) * S;
					return L < H ? L : H;
				}
				case OpKind::FlattenRect:
				{
					const double DX = X - O.X, DZ = Z - O.Z;
					const double C = std::cos(O.YawRad), S = std::sin(O.YawRad);
					// Into the rectangle's frame (web yaw turns local +z toward +x: x = c lx + s lz, z = -s lx + c lz).
					const double LX = C * DX - S * DZ;
					const double LZ = S * DX + C * DZ;
					const double OX = std::fabs(LX) - O.HX, OZ = std::fabs(LZ) - O.HZ;
					const double EX = OX > 0.0 ? OX : 0.0, EZ = OZ > 0.0 ? OZ : 0.0;
					const double D = std::sqrt(EX * EX + EZ * EZ);
					if (D >= Reach && (Reach > 0.0 || D > 0.0)) return H;
					const double W = PatchWeight(D, O.Blend);
					return O.To + (H - O.To) * W;
				}
				}
				return H;
			}

			bool PatchFail(std::string* OutError, size_t Index, const char* What)
			{
				if (OutError)
				{
					char B[160];
					std::snprintf(B, sizeof(B), "ops[%u]: %s", static_cast<unsigned>(Index), What);
					*OutError = B;
				}
				return false;
			}

			/** A required finite number member; false (and an error) when it is missing or not a number. */
			bool PatchNum(const Json& O, const char* Key, double& Out, size_t Index, std::string* OutError)
			{
				const Json& V = O.Get(Key);
				if (!V.IsNumber() || !std::isfinite(V.AsNumber()))
				{
					char B[96];
					std::snprintf(B, sizeof(B), "'%s' must be a number", Key);
					return PatchFail(OutError, Index, B);
				}
				Out = V.AsNumber();
				return true;
			}

			/** An optional finite number member (Default when absent); false when present but not a finite number. */
			bool PatchOptNum(const Json& O, const char* Key, double Default, double& Out, size_t Index, std::string* OutError)
			{
				if (!O.Has(Key)) { Out = Default; return true; }
				return PatchNum(O, Key, Out, Index, OutError);
			}
		}

		bool FromJson(const Json& J, Patch& Out, std::string* OutError)
		{
			Out = Patch();
			if (!J.IsObject())
			{
				if (OutError) *OutError = "terrain patch: the root must be an object";
				return false;
			}
			const Json& Ops = J.Get("ops");
			if (Ops.IsNull()) return true;   // {"version": 1} alone: nothing to patch
			if (!Ops.IsArray())
			{
				if (OutError) *OutError = "terrain patch: 'ops' must be an array";
				return false;
			}
			Patch P;
			for (size_t i = 0; i < Ops.Size(); ++i)
			{
				const Json& O = Ops.At(i);
				if (!O.IsObject()) return PatchFail(OutError, i, "must be an object");
				const std::string Name = O.Str("op");
				Op Q;
				if (!PatchOptNum(O, "blend", 10.0, Q.Blend, i, OutError)) return false;
				if (!PatchNum(O, "to", Q.To, i, OutError)) return false;
				if (Name == "lower_disc")
				{
					Q.Kind = OpKind::LowerDisc;
					if (!PatchNum(O, "x", Q.X, i, OutError) || !PatchNum(O, "z", Q.Z, i, OutError) || !PatchNum(O, "r", Q.R, i, OutError)) return false;
				}
				else if (Name == "lower_capsule")
				{
					Q.Kind = OpKind::LowerCapsule;
					if (!PatchNum(O, "ax", Q.X, i, OutError) || !PatchNum(O, "az", Q.Z, i, OutError) ||
						!PatchNum(O, "bx", Q.BX, i, OutError) || !PatchNum(O, "bz", Q.BZ, i, OutError) || !PatchNum(O, "r", Q.R, i, OutError)) return false;
				}
				else if (Name == "flatten_rect")
				{
					Q.Kind = OpKind::FlattenRect;
					if (!PatchNum(O, "x", Q.X, i, OutError) || !PatchNum(O, "z", Q.Z, i, OutError) ||
						!PatchNum(O, "hx", Q.HX, i, OutError) || !PatchNum(O, "hz", Q.HZ, i, OutError)) return false;
					if (!PatchOptNum(O, "yaw", 0.0, Q.YawRad, i, OutError)) return false;
				}
				else return PatchFail(OutError, i, Name.empty() ? "'op' is missing" : "unknown 'op' (lower_disc | lower_capsule | flatten_rect)");
				if (Q.R < 0.0 || Q.HX < 0.0 || Q.HZ < 0.0) return PatchFail(OutError, i, "sizes must not be negative");
				if (Q.Blend < 0.0) return PatchFail(OutError, i, "'blend' must not be negative");
				P.Ops.push_back(Q);
			}
			PatchBounds(P, P.MinX, P.MinZ, P.MaxX, P.MaxZ);
			Out = P;
			return true;
		}

		double Apply(const Patch& P, double X, double Z, double H)
		{
			// Each op tests its own reach first, so a point away from all of them costs a few
			// multiplies per op and comes back bit-identical.
			for (const Op& O : P.Ops) H = PatchApplyOp(O, X, Z, H);
			return H;
		}

		void ApplyToR16(const Patch& P, unsigned short* Samples, int N, double WorldSizeM, double ZScalePercent)
		{
			if (!Samples || N < 2 || !(WorldSizeM > 0.0) || !(ZScalePercent > 0.0)) return;
			double MinX, MinZ, MaxX, MaxZ;
			// The bounds come from the ops themselves (not P.MinX...), so a patch built in code works too.
			if (!PatchBounds(P, MinX, MinZ, MaxX, MaxZ)) return;
			const double Half = WorldSizeM * 0.5;
			const double Step = WorldSizeM / static_cast<double>(N - 1);
			const double Scale = ZScalePercent / 100.0;
			const int I0 = static_cast<int>(std::floor((MinX + Half) / Step)), I1 = static_cast<int>(std::ceil((MaxX + Half) / Step));
			const int J0 = static_cast<int>(std::floor((MinZ + Half) / Step)), J1 = static_cast<int>(std::ceil((MaxZ + Half) / Step));
			const int IA = I0 < 0 ? 0 : I0, IB = I1 > N - 1 ? N - 1 : I1;
			const int JA = J0 < 0 ? 0 : J0, JB = J1 > N - 1 ? N - 1 : J1;
			for (int j = JA; j <= JB; ++j)
			{
				const double Z = -Half + static_cast<double>(j) * Step;
				unsigned short* Row = Samples + static_cast<size_t>(j) * static_cast<size_t>(N);
				for (int i = IA; i <= IB; ++i)
				{
					const double X = -Half + static_cast<double>(i) * Step;
					const double M = (static_cast<double>(Row[i]) - 32768.0) / 128.0 * Scale;
					const double M2 = Apply(P, X, Z, M);
					if (M2 == M) continue;   // untouched samples are never re-quantised
					// Round half up, as terrain_patch.py does (floor(q + 0.5)), clamped to the encoding.
					const double Q = std::floor(M2 / Scale * 128.0 + 32768.0 + 0.5);
					Row[i] = static_cast<unsigned short>(Q < 0.0 ? 0.0 : (Q > 65535.0 ? 65535.0 : Q));
				}
			}
		}
	}
}
