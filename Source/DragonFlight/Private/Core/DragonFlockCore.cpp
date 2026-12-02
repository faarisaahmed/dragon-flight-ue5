#include "Core/DragonFlockCore.h"

#include <algorithm>
#include <cmath>

// The flocks (DragonFlockCore.h; Docs/Design/IMPL_M4.md §11.1).

namespace DragonCore
{
	namespace Flock
	{
		namespace
		{
			constexpr double MaxFrameS = 0.4;    // a longer frame is clamped (the offscreen game's hitches)
			constexpr double SubStepS = 0.05;
			constexpr int MaxSubSteps = 8;
			constexpr double Gravity = 9.81;
			constexpr double TwoPi = 2.0 * Pi;

			double Ease(double Rate, double H) { return 1.0 - std::exp(-Rate * H); }

			void Relax(Vec3& V, const Vec3& Want, double Rate, double H)
			{
				const double K = Ease(Rate, H);
				V = V + (Want - V) * K;
			}

			void ClampSpeed(Vec3& V, double Max)
			{
				const double L = V.Length();
				if (L > Max && L > 1e-9) V = V * (Max / L);
			}

			Vec3 Norm2D(const Vec3& V)
			{
				const double L = V.Length2D();
				return L > 1e-9 ? Vec3(V.X / L, V.Y / L, 0.0) : Vec3(1.0, 0.0, 0.0);
			}

			Vec3 NormOr(const Vec3& V, const Vec3& Fallback)
			{
				const double L = V.Length();
				return L > 1e-9 ? V * (1.0 / L) : Fallback;
			}

			double Heading(const Vec3& V) { return std::atan2(V.Y, V.X); }

			double WrapPi(double A)
			{
				while (A > Pi) A -= TwoPi;
				while (A < -Pi) A += TwoPi;
				return A;
			}

			/** Velocity toward Want, the bank from the turn it made, the wings stroking or set. */
			void Fly(Agent& B, const Species& S, const Vec3& Want, double Rate, bool bFlapping, double H)
			{
				const double H0 = Heading(B.V);
				const double Sp0 = B.V.Length2D();
				Relax(B.V, Want, Rate, H);
				ClampSpeed(B.V, S.MaxMS);
				B.P = B.P + B.V * H;
				// Bank from the turn rate: tan(bank) = v w / g, eased.
				double Target = 0.0;
				if (Sp0 > 1.0 && B.V.Length2D() > 1.0 && H > 0.0)
				{
					const double W = WrapPi(Heading(B.V) - H0) / H;
					Target = Clamp(std::atan(B.V.Length2D() * W / Gravity), -0.9, 0.9);
				}
				B.Bank += (Target - B.Bank) * Ease(4.0, H);
				B.FlapAmp += ((bFlapping ? 1.0 : 0.0) - B.FlapAmp) * Ease(3.0, H);
				B.Flap = std::fmod(B.Flap + TwoPi * S.FlapHz * H, TwoPi);
			}

			/** A slow per-bird rhythm of beats and glides (GlideShare of the time gliding). */
			bool FlapsNow(const Agent& B, const Species& S)
			{
				const double U = std::fmod(B.T / 5.0 + B.OrbitPhase / TwoPi, 1.0);
				return U >= S.GlideShare;
			}

			void FoldTo(Agent& B, double Target, double Rate, double H) { B.Fold += (Target - B.Fold) * Ease(Rate, H); }

			int SubSteps(double Dt, double& OutH)
			{
				const double D = Clamp(Dt, 0.0, MaxFrameS);
				int N = static_cast<int>(std::ceil(D / SubStepS));
				if (N < 1) N = 1;
				if (N > MaxSubSteps) N = MaxSubSteps;
				OutH = D / N;
				return D > 0.0 ? N : 0;
			}

			/** Where on the orbit slot the bird should be now (and the tangent there). */
			Vec3 OrbitPoint(const Agent& B, const Vec3& C, double RScale, double ZAdd, Vec3* OutTangent)
			{
				const double R = B.OrbitR * RScale;
				const Vec3 P(C.X + std::cos(B.OrbitPhase) * R, C.Y + std::sin(B.OrbitPhase) * R, C.Z + B.OrbitZ + ZAdd);
				if (OutTangent) *OutTangent = Vec3(-std::sin(B.OrbitPhase) * B.OrbitDir, std::cos(B.OrbitPhase) * B.OrbitDir, 0.0);
				return P;
			}

			/** Steer along the orbit slot: the slot's tangent at speed, pulled onto the slot. */
			Vec3 OrbitWant(Agent& B, const Species& S, const Vec3& C, double RScale, double ZAdd, double H)
			{
				const double R = B.OrbitR * RScale;
				B.OrbitPhase = std::fmod(B.OrbitPhase + B.OrbitDir * B.OrbitSpeed * S.CruiseMS / (R > 1.0 ? R : 1.0) * H + TwoPi, TwoPi);
				Vec3 Tan;
				const Vec3 Tgt = OrbitPoint(B, C, RScale, ZAdd, &Tan);
				Vec3 Want = Tan * (S.CruiseMS * B.OrbitSpeed) + (Tgt - B.P) * 0.5;
				Want.Z = Clamp(Want.Z, -4.0, 4.0);
				ClampSpeed(Want, S.MaxMS * 0.9);
				return Want;
			}
		}

		double Rand01(uint32_t& Seed)
		{
			Seed = Seed * 1664525u + 1013904223u;
			return static_cast<double>(Seed >> 8) / 16777216.0;
		}

		const char* ActName(Act A)
		{
			switch (A)
			{
			case Act::Roost: return "roost";
			case Act::Launch: return "launch";
			case Act::Wheel: return "wheel";
			case Act::Return: return "return";
			case Act::Dive: return "dive";
			case Act::Under: return "under";
			case Act::Sit: return "sit";
			case Act::TakeOff: return "takeoff";
			case Act::Scatter: return "scatter";
			case Act::Swim: return "swim";
			}
			return "?";
		}

		bool LoadSpecies(const Json& J, std::vector<Species>& Out, std::string* OutError)
		{
			const Json& L = J.Get("species");
			if (!L.IsArray())
			{
				if (OutError) *OutError = "Species.json: no \"species\" array";
				return false;
			}
			for (size_t i = 0; i < L.Size(); ++i)
			{
				const Json& E = L.At(i);
				if (!E.IsObject() || !E.Get("id").IsString() || E.Str("id").empty())
				{
					if (OutError) *OutError = "Species.json: species " + std::to_string(i) + " has no id";
					return false;
				}
				Species S;
				S.Id = E.Str("id");
				S.bFish = E.Str("kind", "bird") == "fish";
				if (S.bFish) { S.CruiseMS = 1.6; S.MaxMS = 4.0; S.LengthM = 0.3; S.SpanM = 0.0; S.FlapHz = 1.2; S.FlapDeg = 0.0; S.Count = 300; }
				S.LengthM = E.Num("lengthM", S.LengthM);
				S.SpanM = E.Num("spanM", S.SpanM);
				S.CruiseMS = E.Num("cruiseMS", S.CruiseMS);
				S.MaxMS = E.Num("maxMS", S.MaxMS);
				S.FlapHz = E.Num("flapHz", S.FlapHz);
				S.FlapDeg = E.Num("flapDeg", S.FlapDeg);
				S.GlideShare = Clamp(E.Num("glideShare", S.GlideShare), 0.0, 0.95);
				S.TurnPerS = E.Num("turnPerS", S.TurnPerS);
				S.Watch.AlertM = E.Num("alertM", S.Watch.AlertM);
				S.Watch.FleeM = E.Num("fleeM", S.Watch.FleeM);
				S.Watch.SettleS = E.Num("settleS", S.Watch.SettleS);
				S.WaveMS = E.Num("waveMS", S.WaveMS);
				S.Count = static_cast<int>(E.Int("count", S.Count));
				S.WheelRadiusM = E.Num("wheelRadiusM", S.WheelRadiusM);
				S.WheelLowM = E.Num("wheelLowM", S.WheelLowM);
				S.WheelHighM = E.Num("wheelHighM", S.WheelHighM);
				S.DiveEveryS = E.Num("diveEveryS", S.DiveEveryS);
				S.SitS = E.Num("sitS", S.SitS);
				if (S.MaxMS < S.CruiseMS) S.MaxMS = S.CruiseMS;
				if (S.Watch.AlertM < S.Watch.FleeM) S.Watch.AlertM = S.Watch.FleeM;
				Out.push_back(S);
			}
			return true;
		}

		const Species* FindSpecies(const std::vector<Species>& All, const std::string& Id)
		{
			for (const Species& S : All) if (S.Id == Id) return &S;
			return nullptr;
		}

		Pose PoseOf(const Agent& A, const Species& S)
		{
			Pose P;
			P.P = A.P;
			P.bVisible = A.A != Act::Under;
			const double Vh = A.V.Length2D();
			P.YawDeg = Vh > 0.4 ? Heading(A.V) * 180.0 / Pi : A.FacingDeg;
			if (S.bFish)
			{
				P.PitchDeg = Clamp(std::atan2(A.V.Z, Vh > 1e-6 ? Vh : 1e-6) * 180.0 / Pi, -45.0, 45.0);
				P.RollDeg = 38.0 * std::sin(A.Flap);   // the silver flash as it rolls
				return P;
			}
			const bool bStill = A.A == Act::Roost || A.A == Act::Sit || A.A == Act::Under;
			P.PitchDeg = bStill ? (A.A == Act::Roost ? 8.0 : 0.0) : Clamp(std::atan2(A.V.Z, Vh > 1e-6 ? Vh : 1e-6) * 180.0 / Pi, -85.0, 40.0);
			P.RollDeg = bStill ? 0.0 : A.Bank * 180.0 / Pi;
			const double Stroke = S.FlapDeg * A.FlapAmp * std::sin(A.Flap) + 6.0 * (1.0 - A.FlapAmp);
			P.WingDeg = Stroke * (1.0 - A.Fold) + 4.0 * A.Fold;
			P.SweepDeg = 80.0 * A.Fold;
			return P;
		}

		int FindSeaCliffs(const Lift::HeightQuery& H, double Cx, double Cy, double R, int MaxSites, double MinSpacingM, double MinDropM,
			std::vector<CliffSite>& Out)
		{
			std::vector<CliffSite> Cand;
			for (double Rr = 0.4 * R; Rr <= 1.4 * R; Rr += 30.0)
			{
				const int N = std::max(12, static_cast<int>(TwoPi * Rr / 30.0));
				for (int k = 0; k < N; ++k)
				{
					const double A = TwoPi * k / N;
					const double Dx = std::cos(A), Dy = std::sin(A);
					const double Px = Cx + Dx * Rr, Py = Cy + Dy * Rr;
					const double Ht = H.HeightAt(Px, Py);
					if (Ht < 25.0 || Ht > 300.0) continue;
					for (double S = 5.0; S <= 140.0; S += 5.0)
					{
						const double Hq = H.HeightAt(Px + Dx * S, Py + Dy * S);
						if (Hq > 0.5) continue;
						const double Drop = Ht - (Hq > 0.0 ? Hq : 0.0);
						const double Slope = Drop / S;
						if (Drop >= MinDropM && Slope >= 1.0)
						{
							CliffSite C;
							C.TopM = Vec3(Px, Py, Ht);
							C.FootM = Vec3(Px + Dx * S, Py + Dy * S, 0.0);
							C.FaceYawDeg = A * 180.0 / Pi;
							C.DropM = Drop;
							C.Score = Drop * (Slope < 3.0 ? Slope : 3.0);
							Cand.push_back(C);
						}
						break;
					}
				}
			}
			std::stable_sort(Cand.begin(), Cand.end(), [](const CliffSite& A, const CliffSite& B) { return A.Score > B.Score; });
			int Added = 0;
			for (const CliffSite& C : Cand)
			{
				if (Added >= MaxSites) break;
				bool bFar = true;
				for (const CliffSite& O : Out) if (Dist2D(O.TopM, C.TopM) < MinSpacingM) { bFar = false; break; }
				if (!bFar) continue;
				Out.push_back(C);
				++Added;
			}
			return Added;
		}

		void NestsOnFace(const Lift::HeightQuery& H, const CliffSite& Site, int Count, double HalfWidthM, uint32_t Seed, std::vector<Nest>& Out)
		{
			const double A = Site.FaceYawDeg * Pi / 180.0;
			const double Dx = std::cos(A), Dy = std::sin(A), Tx = -Dy, Ty = Dx;
			const double Reach = Dist2D(Site.TopM, Site.FootM) + 60.0;
			for (int Tries = 0; Tries < Count * 6 && static_cast<int>(Out.size()) < Count; ++Tries)
			{
				const double U = (Rand01(Seed) * 2.0 - 1.0) * HalfWidthM;
				const double F = 0.15 + 0.7 * Rand01(Seed);
				// Start at the crest on this line (the highest point within 15 m of the lip, inland or out): a stack's rim can be
				// a narrow ridge with a hollow behind it, and starting further inland would find the inner slope instead.
				double Sx = Site.TopM.X + Tx * U, Sy = Site.TopM.Y + Ty * U;
				{
					double Best = -1e9, BestS = 0.0;
					for (double S0 = -15.0; S0 <= 15.0; S0 += 1.5)
					{
						const double Hs = H.HeightAt(Sx + Dx * S0, Sy + Dy * S0);
						if (Hs > Best) { Best = Hs; BestS = S0; }
					}
					Sx += Dx * BestS;
					Sy += Dy * BestS;
				}
				const double Lip = H.HeightAt(Sx, Sy);
				const double Z = F * Site.DropM;
				if (Lip < Z + 3.0) continue;
				double Prev = Lip;
				for (double S = 1.0; S <= Reach + 30.0; S += 1.0)
				{
					const double Hs = H.HeightAt(Sx + Dx * S, Sy + Dy * S);
					if (Hs < Z)
					{
						const double T = Prev - Hs > 1e-6 ? (Prev - Z) / (Prev - Hs) : 0.0;
						const double Sc = S - 1.0 + T;
						Nest N;
						N.P = Vec3(Sx + Dx * (Sc + 0.5), Sy + Dy * (Sc + 0.5), Z + 0.05);
						N.FacingDeg = Site.FaceYawDeg + (Rand01(Seed) - 0.5) * 50.0;
						Out.push_back(N);
						break;
					}
					Prev = Hs;
				}
			}
		}

		// --- Colony --------------------------------------------------------------------------------------------

		void Colony::Build(const Species& S, const std::vector<Nest>& InNests, const CliffSite& InSite, uint32_t InSeed)
		{
			Sp = S;
			Site = InSite;
			Nests = InNests;
			Seed = InSeed ? InSeed : 1u;
			Birds.clear();
			Watch.Reset();
			bStartled = false;
			StartleT = 0.0;
			StartleCount = 0;
			const double A = Site.FaceYawDeg * Pi / 180.0;
			SeaCentre = Vec3(Site.FootM.X + std::cos(A) * Sp.WheelRadiusM * 1.2, Site.FootM.Y + std::sin(A) * Sp.WheelRadiusM * 1.2, 0.0);
			const int N = std::min(static_cast<int>(Nests.size()), Sp.Count);
			const double DirMain = Rand01(Seed) < 0.5 ? 1.0 : -1.0;
			// They wheel across the height of their own ledges (and a little below and above), not at a fixed height.
			double ZLo = 1e9, ZHi = -1e9;
			for (int i = 0; i < N; ++i) { ZLo = std::min(ZLo, Nests[static_cast<size_t>(i)].P.Z); ZHi = std::max(ZHi, Nests[static_cast<size_t>(i)].P.Z); }
			if (N == 0) { ZLo = Sp.WheelLowM; ZHi = Sp.WheelHighM; }
			ZLo = std::max(Sp.WheelLowM, ZLo - 10.0);
			ZHi = std::max(ZLo + 10.0, ZHi + 15.0);
			for (int i = 0; i < N; ++i)
			{
				Agent B;
				B.Seed = Seed ^ (0x9E3779B9u * static_cast<uint32_t>(i + 1));
				B.Home = i;
				B.P = Nests[static_cast<size_t>(i)].P;
				B.FacingDeg = Nests[static_cast<size_t>(i)].FacingDeg;
				B.Fold = 1.0;
				B.OrbitR = Sp.WheelRadiusM * (0.55 + 0.9 * Rand01(B.Seed));
				B.OrbitZ = ZLo + (ZHi - ZLo) * Rand01(B.Seed);
				B.OrbitPhase = TwoPi * Rand01(B.Seed);
				B.OrbitDir = Rand01(B.Seed) < 0.85 ? DirMain : -DirMain;
				B.OrbitSpeed = 0.85 + 0.3 * Rand01(B.Seed);
				B.Flap = TwoPi * Rand01(B.Seed);
				if (Rand01(B.Seed) < 0.08)
				{
					// A few are always out over the sea.
					B.A = Act::Wheel;
					B.Fold = 0.0;
					Vec3 Tan;
					B.P = OrbitPoint(B, SeaCentre, 1.0, 0.0, &Tan);
					B.V = Tan * Sp.CruiseMS;
				}
				Birds.push_back(B);
			}
			SwapT = 2.0;
		}

		int Colony::NearestNest(const Vec3& P, double* OutDistM) const
		{
			int Best = -1;
			double BestD = 1e18;
			for (size_t i = 0; i < Nests.size(); ++i)
			{
				const double D = Dist(Nests[i].P, P);
				if (D < BestD) { BestD = D; Best = static_cast<int>(i); }
			}
			if (OutDistM) *OutDistM = Best >= 0 ? BestD : 1e9;
			return Best;
		}

		int Colony::CountIn(Act A) const
		{
			int N = 0;
			for (const Agent& B : Birds) N += B.A == A ? 1 : 0;
			return N;
		}

		void Colony::Startle(const Vec3& From)
		{
			bStartled = true;
			StartleT = 0.0;
			StartleFrom = From;
			StartleCount = 0;
			Watch.ForceFlee();
			for (Agent& B : Birds)
			{
				if (B.A == Act::Roost || B.A == Act::Return)
				{
					const Vec3 At = B.A == Act::Roost ? B.P : Nests[static_cast<size_t>(B.Home)].P;
					B.Wait = Dist(At, From) / (Sp.WaveMS > 1.0 ? Sp.WaveMS : 1.0) + 0.25 * Rand01(B.Seed) + 1e-3;
					if (B.A == Act::Return) { B.A = Act::Wheel; B.Wait = 0.0; }
				}
				++StartleCount;
			}
		}

		void Colony::Tick(double Dt, const Approach::Stimulus& Him, const Vec3& HimM)
		{
			double H = 0.0;
			const int N = SubSteps(Dt, H);
			if (N == 0) return;
			const double D = H * N;
			(void)HimM;
			Watch.Tick(Sp.Watch, Him, D);
			if (Watch.JustFled() && !bStartled)
			{
				double Dn = 0.0;
				const int Near = NearestNest(HimM, &Dn);
				Startle(Near >= 0 ? Nests[static_cast<size_t>(Near)].P : Site.TopM);
			}
			if (bStartled)
			{
				StartleT += D;
				if (StartleT > Sp.Watch.SettleS && Watch.Get() != Approach::Level::Flee) bStartled = false;
			}
			// The wave: a roosting bird lifts off as the front reaches its ledge.
			for (Agent& B : Birds)
				if (B.A == Act::Roost && B.Wait > 0.0)
				{
					B.Wait -= D;
					if (B.Wait <= 0.0) { B.Wait = 0.0; B.A = Act::Launch; B.T = 0.0; }
				}
			// Life on the ledges while all is calm: now and then one goes out and one comes back.
			if (!bStartled && !Birds.empty())
			{
				SwapT -= D;
				if (SwapT <= 0.0)
				{
					SwapT = 1.5 + 3.0 * Rand01(Seed);
					Agent& Out = Birds[static_cast<size_t>(Rand01(Seed) * Birds.size()) % Birds.size()];
					if (Out.A == Act::Roost && Out.Wait <= 0.0) { Out.A = Act::Launch; Out.T = 0.0; }
					Agent& In = Birds[static_cast<size_t>(Rand01(Seed) * Birds.size()) % Birds.size()];
					if (In.A == Act::Wheel && In.T > 20.0) { In.A = Act::Return; In.T = 0.0; }
				}
			}
			// After the scare, back to the ledges in ones and twos.
			if (!bStartled)
				for (Agent& B : Birds)
					if (B.A == Act::Wheel && B.T > 12.0 && B.Wait <= 0.0 && Rand01(B.Seed) < 0.15 * D) { B.A = Act::Return; B.T = 0.0; }
			for (int s = 0; s < N; ++s)
				for (Agent& B : Birds) Step(B, H);
		}

		void Colony::Step(Agent& B, double H)
		{
			B.T += H;
			switch (B.A)
			{
			case Act::Roost:
			{
				const Nest& Nn = Nests[static_cast<size_t>(B.Home)];
				B.P = Nn.P;
				B.V = Vec3();
				B.FacingDeg = Nn.FacingDeg;
				FoldTo(B, 1.0, 6.0, H);
				B.FlapAmp += (0.0 - B.FlapAmp) * Ease(6.0, H);
				B.Bank = 0.0;
				break;
			}
			case Act::Launch:
			{
				// Off the ledge: drop away from the rock, beating hard, then out and up.
				const double A = B.FacingDeg * Pi / 180.0;
				const Vec3 Out(std::cos(A), std::sin(A), 0.0);
				Vec3 Want = Out * (Sp.CruiseMS * 0.9) + Vec3(0.0, 0.0, B.T < 0.7 ? -5.0 : 2.5);
				if (bStartled) Want = Want + Norm2D(B.P - StartleFrom) * 4.0;
				FoldTo(B, 0.0, 8.0, H);
				Fly(B, Sp, Want, 3.0, true, H);
				if (B.T > 2.2) { B.A = Act::Wheel; B.T = 0.0; }
				break;
			}
			case Act::Wheel:
			{
				// Startled, the wheel is wider and higher (the "clouds of wings").
				const double RS = bStartled ? 1.6 : 1.0;
				const double ZA = bStartled ? 15.0 : 0.0;
				const Vec3 Want = OrbitWant(B, Sp, SeaCentre, RS, ZA, H);
				FoldTo(B, 0.0, 4.0, H);
				Fly(B, Sp, Want, Sp.TurnPerS, Want.Z > 1.0 || FlapsNow(B, Sp), H);
				break;
			}
			case Act::Return:
			{
				// In from the sea: to a point 14 m out in front of the ledge, then glide in and land.
				const Nest& Nn = Nests[static_cast<size_t>(B.Home)];
				const double A = Nn.FacingDeg * Pi / 180.0;
				const Vec3 Front = Nn.P + Vec3(std::cos(A) * 14.0, std::sin(A) * 14.0, -2.0);
				const double DFront = Dist(B.P, Front), DNest = Dist(B.P, Nn.P);
				const bool bFinal = DFront < 6.0 || DNest < 14.0;
				const Vec3 Tgt = bFinal ? Nn.P : Front;
				const double D = bFinal ? DNest : DFront;
				const double Speed = Clamp(0.7 * D + 1.5, 1.5, Sp.CruiseMS);
				const Vec3 Want = NormOr(Tgt - B.P, Vec3(1, 0, 0)) * Speed;
				Fly(B, Sp, Want, bFinal ? 4.0 : Sp.TurnPerS, bFinal || FlapsNow(B, Sp), H);
				if (DNest < 1.0 || B.T > 45.0) { B.A = Act::Roost; B.T = 0.0; B.P = Nn.P; B.V = Vec3(); }
				break;
			}
			default:
				B.A = Act::Wheel;
				break;
			}
		}

		// --- Raft ----------------------------------------------------------------------------------------------

		void Raft::Build(const Species& S, int Count, const Vec3& CentreM, double ShoalRadiusM, uint32_t InSeed)
		{
			Sp = S;
			Centre = CentreM;
			ShoalR = ShoalRadiusM > 10.0 ? ShoalRadiusM : 10.0;
			Seed = InSeed ? InSeed : 1u;
			Birds.clear();
			Watch.Reset();
			SplashList.clear();
			Dives = 0;
			const double DirMain = Rand01(Seed) < 0.5 ? 1.0 : -1.0;
			for (int i = 0; i < Count; ++i)
			{
				Agent B;
				B.Seed = Seed ^ (0x85EBCA6Bu * static_cast<uint32_t>(i + 1));
				B.OrbitR = ShoalR * (0.2 + 0.6 * Rand01(B.Seed));   // a tight wheel over the boil
				B.OrbitZ = Sp.WheelLowM + (Sp.WheelHighM - Sp.WheelLowM) * Rand01(B.Seed);
				B.OrbitPhase = TwoPi * Rand01(B.Seed);
				B.OrbitDir = Rand01(B.Seed) < 0.7 ? DirMain : -DirMain;
				B.OrbitSpeed = 0.85 + 0.3 * Rand01(B.Seed);
				B.Flap = TwoPi * Rand01(B.Seed);
				B.Wait = Sp.DiveEveryS * (0.1 + 1.6 * Rand01(B.Seed));
				if (Rand01(B.Seed) < 0.3)
				{
					B.A = Act::Sit;
					const double A = TwoPi * Rand01(B.Seed), R = ShoalR * 0.8 * std::sqrt(Rand01(B.Seed));
					B.P = Vec3(Centre.X + std::cos(A) * R, Centre.Y + std::sin(A) * R, Centre.Z + 0.12);
					B.FacingDeg = 360.0 * Rand01(B.Seed);
					B.Fold = 1.0;
					B.Wait = Sp.SitS * (0.2 + 1.2 * Rand01(B.Seed));
				}
				else
				{
					B.A = Act::Wheel;
					Vec3 Tan;
					B.P = OrbitPoint(B, Centre, 1.0, 0.0, &Tan);
					B.V = Tan * Sp.CruiseMS;
				}
				Birds.push_back(B);
			}
		}

		int Raft::CountIn(Act A) const
		{
			int N = 0;
			for (const Agent& B : Birds) N += B.A == A ? 1 : 0;
			return N;
		}

		void Raft::Tick(double Dt, const Vec3& CentreM, const Approach::Stimulus& Him, const Vec3& HimM)
		{
			double H = 0.0;
			const int N = SubSteps(Dt, H);
			if (N == 0) return;
			const Vec3 Move = CentreM - Centre;
			Centre = CentreM;
			Threat = HimM;
			Watch.Tick(Sp.Watch, Him, H * N);
			const bool bFlee = Watch.Get() == Approach::Level::Flee;
			for (Agent& B : Birds)
			{
				// Birds on the water drift with the shoal they sit on.
				if (B.A == Act::Sit || B.A == Act::Under) B.P = B.P + Vec3(Move.X, Move.Y, 0.0);
				if (bFlee && B.A != Act::Scatter && B.A != Act::Under) { B.A = Act::Scatter; B.T = 0.0; }
				else if (!bFlee && B.A == Act::Scatter && B.T > 4.0) { B.A = Act::Wheel; B.T = 0.0; B.Wait = Sp.DiveEveryS * (0.5 + Rand01(B.Seed)); }
			}
			for (int s = 0; s < N; ++s)
				for (Agent& B : Birds) Step(B, H);
		}

		void Raft::Step(Agent& B, double H)
		{
			B.T += H;
			const double Sea = Centre.Z;
			switch (B.A)
			{
			case Act::Wheel:
			{
				const Vec3 Want = OrbitWant(B, Sp, Centre, 1.0, 0.0, H);
				FoldTo(B, 0.0, 4.0, H);
				Fly(B, Sp, Want, Sp.TurnPerS, Want.Z > 1.0 || FlapsNow(B, Sp), H);
				B.Wait -= H;
				if (B.Wait <= 0.0)
				{
					// Tip over onto a fish: a point in the shoal, ahead and below.
					B.A = Act::Dive;
					B.T = 0.0;
					const double A = TwoPi * Rand01(B.Seed), R = ShoalR * 0.7 * std::sqrt(Rand01(B.Seed));
					const Vec3 Ahead = B.P + Norm2D(B.V) * (B.P.Z - Sea) * 0.35;
					const Vec3 Pick(Centre.X + std::cos(A) * R, Centre.Y + std::sin(A) * R, Sea);
					// Aim between the point ahead and the pick, so the plunge is steep but not a hairpin. The aim
					// lives in the velocity's direction from here on (the dive only steepens it).
					const Vec3 Aim((Ahead.X + Pick.X) * 0.5, (Ahead.Y + Pick.Y) * 0.5, Sea);
					const Vec3 To = Aim - B.P;
					const double Sp0 = B.V.Length() * 0.6;
					B.V = NormOr(Vec3(To.X, To.Y, To.Z * 0.6), Vec3(0, 0, -1)) * (Sp0 > 6.0 ? Sp0 : 6.0);
					B.Wait = 0.0;
				}
				break;
			}
			case Act::Dive:
			{
				// Wings half back as it tips over, then the arrow: near-vertical, accelerating to the water.
				const double Speed = Clamp(10.0 + 20.0 * B.T, 10.0, Sp.MaxMS);
				Vec3 Dir = NormOr(B.V, Vec3(0, 0, -1));
				Dir = NormOr(Dir + Vec3(0.0, 0.0, -3.0 * H), Vec3(0, 0, -1));   // steepens toward the vertical (~70 deg after a second)
				const Vec3 Want = Dir * Speed;
				FoldTo(B, B.T < 0.4 ? 0.45 : 1.0, B.T < 0.4 ? 5.0 : 9.0, H);
				Fly(B, Sp, Want, 6.0, false, H);
				if (B.P.Z <= Sea)
				{
					B.P.Z = Sea;
					SplashList.push_back(B.P);
					++Dives;
					B.A = Act::Under;
					B.T = 0.0;
					B.V = Vec3();
					B.Wait = 0.7 + 0.8 * Rand01(B.Seed);
				}
				break;
			}
			case Act::Under:
				B.Wait -= H;
				if (B.Wait <= 0.0)
				{
					B.A = Act::Sit;
					B.T = 0.0;
					B.P.Z = Sea + 0.12;
					B.FacingDeg = 360.0 * Rand01(B.Seed);
					B.Wait = Sp.SitS * (0.4 + 1.2 * Rand01(B.Seed));
				}
				break;
			case Act::Sit:
				B.V = Vec3();
				B.P.Z = Sea + 0.12 + 0.06 * std::sin(B.T * 1.7 + B.OrbitPhase);
				FoldTo(B, 1.0, 5.0, H);
				B.FlapAmp += (0.0 - B.FlapAmp) * Ease(5.0, H);
				B.Bank = 0.0;
				B.Wait -= H;
				if (B.Wait <= 0.0) { B.A = Act::TakeOff; B.T = 0.0; }
				break;
			case Act::TakeOff:
			{
				// Pattering off the water into the wind of its own wings.
				const double A = B.FacingDeg * Pi / 180.0;
				const Vec3 Want(std::cos(A) * (4.0 + 5.0 * B.T), std::sin(A) * (4.0 + 5.0 * B.T), B.T > 1.0 ? 3.0 : 0.4);
				FoldTo(B, 0.0, 6.0, H);
				Fly(B, Sp, Want, 3.0, true, H);
				if (B.P.Z < Sea + 0.12) { B.P.Z = Sea + 0.12; if (B.V.Z < 0.0) B.V.Z = 0.0; }
				if (B.T > 2.6) { B.A = Act::Wheel; B.T = 0.0; B.Wait = Sp.DiveEveryS * (0.5 + Rand01(B.Seed)); }
				break;
			}
			case Act::Scatter:
			{
				// Away from him and up, then a wide high wheel until he has gone.
				Vec3 Want;
				if (B.T < 4.0) Want = Norm2D(B.P - Threat) * (Sp.MaxMS * 0.8) + Vec3(0.0, 0.0, B.P.Z - Sea < 45.0 ? 4.0 : 0.0);
				else Want = OrbitWant(B, Sp, Centre, 2.2, 25.0, H);
				FoldTo(B, 0.0, 6.0, H);
				Fly(B, Sp, Want, 2.5, true, H);
				if (B.P.Z < Sea + 0.12) { B.P.Z = Sea + 0.12; if (B.V.Z < 0.0) B.V.Z = 0.0; }
				break;
			}
			default:
				B.A = Act::Wheel;
				break;
			}
		}

		// --- School --------------------------------------------------------------------------------------------

		void School::Build(const Species& S, int Count, const Vec3& CentreM, double ShoalRadiusM, uint32_t InSeed)
		{
			Sp = S;
			Centre = CentreM;
			ShoalR = ShoalRadiusM > 10.0 ? ShoalRadiusM : 10.0;
			Seed = InSeed ? InSeed : 1u;
			Clock = 0.0;
			Fish.clear();
			Balls.clear();
			const int NB = ShoalR > 90.0 ? 4 : 3;
			for (int b = 0; b < NB; ++b)
			{
				Ball Bl;
				Bl.Ang = TwoPi * Rand01(Seed);
				Bl.Dist = ShoalR * (0.1 + 0.45 * Rand01(Seed));
				Bl.Rad = 8.0 + 8.0 * Rand01(Seed);
				Bl.Drift = (Rand01(Seed) < 0.5 ? -1.0 : 1.0) * (0.01 + 0.02 * Rand01(Seed));
				Balls.push_back(Bl);
			}
			for (int i = 0; i < Count; ++i)
			{
				Agent F;
				F.Seed = Seed ^ (0xC2B2AE35u * static_cast<uint32_t>(i + 1));
				F.A = Act::Swim;
				F.Home = i % NB;
				F.OrbitR = Balls[static_cast<size_t>(F.Home)].Rad * std::sqrt(0.05 + 0.95 * Rand01(F.Seed));
				F.OrbitZ = -(0.15 + 1.5 * Rand01(F.Seed) * Rand01(F.Seed));
				F.OrbitPhase = TwoPi * Rand01(F.Seed);
				F.OrbitDir = Rand01(F.Seed) < 0.9 ? 1.0 : -1.0;
				F.OrbitSpeed = 0.75 + 0.5 * Rand01(F.Seed);
				F.Flap = TwoPi * Rand01(F.Seed);
				F.Wait = 2.0 + 30.0 * Rand01(F.Seed);
				Fish.push_back(F);
			}
			Tick(0.0, CentreM);
		}

		Vec3 School::BallCentre(int I) const
		{
			if (I < 0 || I >= static_cast<int>(Balls.size())) return Centre;
			const Ball& B = Balls[static_cast<size_t>(I)];
			return Vec3(Centre.X + std::cos(B.Ang) * B.Dist, Centre.Y + std::sin(B.Ang) * B.Dist, Centre.Z);
		}

		void School::Scare(const Vec3& P)
		{
			int Best = -1;
			double BestD = 1e18;
			for (int b = 0; b < static_cast<int>(Balls.size()); ++b)
			{
				const double D = Dist2D(BallCentre(b), P);
				if (D < BestD) { BestD = D; Best = b; }
			}
			if (Best >= 0 && BestD < Balls[static_cast<size_t>(Best)].Rad + 20.0) Balls[static_cast<size_t>(Best)].Split = 1.0;
		}

		void School::Tick(double Dt, const Vec3& CentreM)
		{
			// Kinematic (positions are a function of the clock), so any Dt is stable.
			const double D = Clamp(Dt, 0.0, MaxFrameS);
			Centre = CentreM;
			Clock += D;
			for (Ball& B : Balls)
			{
				B.Ang = std::fmod(B.Ang + B.Drift * D + TwoPi, TwoPi);
				B.Split = B.Split - D / 3.0 > 0.0 ? B.Split - D / 3.0 : 0.0;
			}
			for (Agent& F : Fish)
			{
				const Ball& B = Balls[static_cast<size_t>(F.Home)];
				const double R = F.OrbitR * (1.0 + 1.6 * B.Split) > 0.5 ? F.OrbitR * (1.0 + 1.6 * B.Split) : 0.5;
				F.OrbitPhase = std::fmod(F.OrbitPhase + F.OrbitDir * F.OrbitSpeed * Sp.CruiseMS / R * D + TwoPi, TwoPi);
				const Vec3 C = BallCentre(F.Home);
				double Z = F.OrbitZ;
				// Now and then one breaks the surface: the boil.
				F.Wait -= D;
				if (F.Wait < 0.0)
				{
					const double T = -F.Wait;
					if (T < 0.6) Z = F.OrbitZ + (0.4 - F.OrbitZ) * std::sin(Pi * T / 0.6);
					else F.Wait = 4.0 + 40.0 * Rand01(F.Seed);
				}
				const Vec3 NewP(C.X + std::cos(F.OrbitPhase) * R, C.Y + std::sin(F.OrbitPhase) * R, C.Z + Z);
				F.V = D > 1e-6 ? (NewP - F.P) * (1.0 / D) : Vec3(-std::sin(F.OrbitPhase) * F.OrbitDir, std::cos(F.OrbitPhase) * F.OrbitDir, 0.0);
				F.P = NewP;
				F.Flap = std::fmod(F.Flap + TwoPi * Sp.FlapHz * D * (0.7 + 0.6 * F.OrbitSpeed), TwoPi);
				F.T += D;
			}
		}
	}
}
