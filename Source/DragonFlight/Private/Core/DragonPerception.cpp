#include "Core/DragonPerception.h"

#include "Core/DragonCoreTypes.h"
#include "Core/DragonHuntCore.h"
#include "Core/DragonJson.h"

#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

// A port of the formulas in DragonPerception.h, line by line and in the order written there.
// Tools/hunt_reference.py is the independent Python port of the same comments; the two must agree
// to 1e-4 on Data/Hunt/perception_cases.json. So nothing here is "improved" on its own: a change
// starts in the header comment, then goes into both ports.

namespace DragonCore
{
	namespace Hunt
	{
		namespace Perception
		{
			namespace
			{
				constexpr double PcDegToRad = Pi / 180.0;

				const double PcGroundLum[static_cast<int>(GroundKind::Count)] =
				{
					0.8,    // Snow
					0.45,   // Sand
					0.25,   // Grass
					0.18,   // Rock
					0.08,   // Forest
					0.10,   // Sea
					0.35    // SeaGlitter
				};

				const char* const PcGroundNames[static_cast<int>(GroundKind::Count)] =
				{
					"snow", "sand", "grass", "rock", "forest", "sea", "glitter"
				};

				/** Unit vector for an elevation and a UE yaw (both rad): (cos e cos az, cos e sin az, sin e). */
				Vec3 PcDirOf(double ElevRad, double YawRad)
				{
					return Vec3(std::cos(ElevRad) * std::cos(YawRad), std::cos(ElevRad) * std::sin(YawRad), std::sin(ElevRad));
				}

				/** Angle between two unit vectors, rad. The clamp keeps acos off NaN for rounding past 1. */
				double PcAngleBetween(const Vec3& A, const Vec3& B)
				{
					return std::acos(Clamp(Dot(A, B), -1.0, 1.0));
				}

				// --- the case-file reader: lenient on missing members (they keep the struct defaults),
				// strict on wrong types, so a typo in a hand-edited case is an error and not a silent 0.

				bool PcFail(std::string* OutError, const std::string& Msg)
				{
					if (OutError) *OutError = Msg;
					return false;
				}

				bool PcNum(const Json& O, const char* Key, double& Out, const std::string& Ctx, std::string* OutError)
				{
					const Json* V = O.Find(Key);
					if (!V) return true;
					if (!V->IsNumber() || !std::isfinite(V->AsNumber())) return PcFail(OutError, Ctx + "." + Key + " must be a number");
					Out = V->AsNumber();
					return true;
				}

				bool PcBool(const Json& O, const char* Key, bool& Out, const std::string& Ctx, std::string* OutError)
				{
					const Json* V = O.Find(Key);
					if (!V) return true;
					if (!V->IsBool()) return PcFail(OutError, Ctx + "." + Key + " must be true or false");
					Out = V->AsBool();
					return true;
				}

				bool PcVec(const Json& O, const char* Key, Vec3& Out, const std::string& Ctx, std::string* OutError)
				{
					const Json* V = O.Find(Key);
					if (!V) return true;
					if (!V->IsArray() || V->Size() != 3 || !V->At(0).IsNumber() || !V->At(1).IsNumber() || !V->At(2).IsNumber())
					{
						return PcFail(OutError, Ctx + "." + Key + " must be [x, y, z]");
					}
					Out = Vec3(V->At(0).AsNumber(), V->At(1).AsNumber(), V->At(2).AsNumber());
					return true;
				}

				bool PcObj(const Json& O, const char* Key, const Json*& Out, const std::string& Ctx, std::string* OutError)
				{
					Out = O.Find(Key);
					if (!Out) return true;
					if (!Out->IsObject()) return PcFail(OutError, Ctx + "." + Key + " must be an object");
					return true;
				}

				bool PcDifficultyFromName(const std::string& Name, Difficulty& Out)
				{
					if (Name == "gentle") { Out = Difficulty::Gentle; return true; }
					if (Name == "watchful" || Name == "standard") { Out = Difficulty::Watchful; return true; }
					if (Name == "relentless") { Out = Difficulty::Relentless; return true; }
					if (Name == "custom") { Out = Difficulty::Custom; return true; }
					return false;
				}

				bool PcParseTerrain(const Json& O, CaseTerrain& T, const std::string& Ctx, std::string* OutError)
				{
					if (!PcNum(O, "base", T.Base, Ctx, OutError)) return false;
					if (!PcNum(O, "slopeX", T.SlopeX, Ctx, OutError)) return false;
					if (const Json* R = O.Find("ridges"))
					{
						if (!R->IsArray()) return PcFail(OutError, Ctx + ".ridges must be an array");
						for (size_t i = 0; i < R->Size(); ++i)
						{
							const std::string RC = Ctx + ".ridges[" + std::to_string(i) + "]";
							const Json& Item = R->At(i);
							if (!Item.IsObject()) return PcFail(OutError, RC + " must be an object");
							CaseTerrain::Ridge Rd;
							if (!PcNum(Item, "x", Rd.X, RC, OutError)) return false;
							if (!PcNum(Item, "h", Rd.H, RC, OutError)) return false;
							if (!PcNum(Item, "w", Rd.W, RC, OutError)) return false;
							if (!(Rd.W > 0.0)) return PcFail(OutError, RC + ".w must be > 0");
							T.Ridges.push_back(Rd);
						}
					}
					if (const Json* F = O.Find("forest"))
					{
						if (!F->IsArray()) return PcFail(OutError, Ctx + ".forest must be an array");
						for (size_t i = 0; i < F->Size(); ++i)
						{
							const std::string FC = Ctx + ".forest[" + std::to_string(i) + "]";
							const Json& Item = F->At(i);
							if (!Item.IsObject()) return PcFail(OutError, FC + " must be an object");
							CaseTerrain::Band B;
							if (!PcNum(Item, "x0", B.X0, FC, OutError)) return false;
							if (!PcNum(Item, "x1", B.X1, FC, OutError)) return false;
							if (!PcNum(Item, "c", B.C, FC, OutError)) return false;
							T.Forest.push_back(B);
						}
					}
					if (const Json* K = O.Find("kind"))
					{
						if (!K->IsString() || !GroundKindFromName(K->AsString(), T.Kind))
						{
							return PcFail(OutError, Ctx + ".kind must be one of snow, sand, grass, rock, forest, sea, glitter");
						}
					}
					return true;
				}

				bool PcParseEnv(const Json& O, Environment& E, const std::string& Ctx, std::string* OutError)
				{
					double SunAzDeg = 0.0, MoonAzDeg = 0.0;
					if (!PcNum(O, "sunElevDeg", E.SunElevDeg, Ctx, OutError)) return false;
					if (!PcNum(O, "sunAzDeg", SunAzDeg, Ctx, OutError)) return false;
					if (!PcNum(O, "overcast", E.Overcast, Ctx, OutError)) return false;
					if (!PcNum(O, "rain", E.Rain, Ctx, OutError)) return false;
					if (!PcBool(O, "fog", E.bFog, Ctx, OutError)) return false;
					if (!PcBool(O, "storm", E.bStorm, Ctx, OutError)) return false;
					if (!PcBool(O, "moonUp", E.bMoonUp, Ctx, OutError)) return false;
					if (!PcNum(O, "moonAzDeg", MoonAzDeg, Ctx, OutError)) return false;
					if (!PcNum(O, "moonElevDeg", E.MoonElevDeg, Ctx, OutError)) return false;
					if (!PcBool(O, "aurora", E.bAurora, Ctx, OutError)) return false;
					if (!PcBool(O, "lightning", E.bLightning, Ctx, OutError)) return false;
					// Degrees in the file, radians inside (the *Deg members stay degrees).
					E.SunAzRad = SunAzDeg * PcDegToRad;
					E.MoonAzRad = MoonAzDeg * PcDegToRad;
					return true;
				}

				bool PcParseObs(const Json& O, Observer& Ob, const std::string& Ctx, std::string* OutError)
				{
					double FacingDeg = 0.0;
					if (!PcVec(O, "eye", Ob.EyeM, Ctx, OutError)) return false;
					if (!PcNum(O, "facingDeg", FacingDeg, Ctx, OutError)) return false;
					if (!PcNum(O, "attention", Ob.Attention, Ctx, OutError)) return false;
					if (!PcBool(O, "keen", Ob.bKeen, Ctx, OutError)) return false;
					if (!PcNum(O, "roleSight", Ob.RoleSight, Ctx, OutError)) return false;
					if (!PcNum(O, "ownLight", Ob.OwnLight, Ctx, OutError)) return false;
					Ob.FacingYaw = FacingDeg * PcDegToRad;
					return true;
				}

				bool PcParseDragon(const Json& O, Case& C, const std::string& Ctx, std::string* OutError)
				{
					StealthSample& S = C.Dragon;
					if (!PcVec(O, "pos", S.PosM, Ctx, OutError)) return false;
					if (!PcVec(O, "vel", S.VelM, Ctx, OutError)) return false;
					if (!PcBool(O, "air", S.bAir, Ctx, OutError)) return false;
					if (!PcNum(O, "size", S.Size, Ctx, OutError)) return false;
					if (!PcNum(O, "motion", S.Motion, Ctx, OutError)) return false;
					if (!PcNum(O, "noiseR", S.NoiseR, Ctx, OutError)) return false;
					if (!PcNum(O, "lightOn", S.LightOn, Ctx, OutError)) return false;
					if (!PcNum(O, "plasmaGlow", S.PlasmaGlow, Ctx, OutError)) return false;
					if (!PcNum(O, "wet", S.Wet, Ctx, OutError)) return false;
					if (!PcNum(O, "agl", C.DragonAgl, Ctx, OutError)) return false;
					if (!PcNum(O, "forestAt", C.DragonForestAt, Ctx, OutError)) return false;
					return true;
				}

				void PcAppend(std::string& Out, const char* Key, double V)
				{
					char Buf[64];
					std::snprintf(Buf, sizeof(Buf), " %s=%.4f", Key, V);
					Out += Buf;
				}
			}

			double GroundLumBase(GroundKind K)
			{
				const int I = static_cast<int>(K);
				return (I >= 0 && I < static_cast<int>(GroundKind::Count)) ? PcGroundLum[I] : PcGroundLum[static_cast<int>(GroundKind::Grass)];
			}

			double Night01(const Environment& E)
			{
				return Smoothstep((6.0 - E.SunElevDeg) / 14.0, 0.0, 1.0);
			}

			double Daylight(const Environment& E)
			{
				const double Night = Night01(E);
				return (1.0 - Night * (1.0 - Moon)) * (1.0 - 0.25 * E.Overcast * (1.0 - Night));
			}

			double Haze(const Environment& E)
			{
				return E.bFog ? 0.45 : 1.0 - 0.15 * E.Overcast - 0.35 * E.Rain;
			}

			bool IsDark(const Environment& E)
			{
				return Night01(E) > 0.5;
			}

			double NoiseScale(const Environment& E)
			{
				return (1.0 - 0.4 * E.Rain) * (E.bStorm ? 0.6 : 1.0);
			}

			double SkyLum(const Environment& E, double RayElev, double RayYaw)
			{
				if (E.bLightning) return 1.0;

				double Day = Lerp(0.85, 0.6, Clamp(RayElev / (Pi / 2.0), 0.0, 1.0));
				Day = Lerp(Day, 0.7, E.Overcast);

				const double Dusk = Lerp(0.12, 0.3, (1.0 + std::cos(RayYaw - E.SunAzRad)) / 2.0);

				double NightLum = 0.02;
				if (E.bMoonUp)
				{
					const Vec3 Ray = PcDirOf(RayElev, RayYaw);
					const Vec3 MoonDir = PcDirOf(E.MoonElevDeg * PcDegToRad, E.MoonAzRad);
					if (PcAngleBetween(Ray, MoonDir) < 25.0 * PcDegToRad) NightLum = 0.08;
				}
				if (E.bAurora) NightLum = NightLum > 0.15 ? NightLum : 0.15;

				const double Elev = E.SunElevDeg;
				if (Elev >= 10.0) return Day;
				if (Elev >= -4.0) return Lerp(Dusk, Day, Smoothstep(Elev, -4.0, 10.0));
				if (Elev >= -12.0) return Lerp(NightLum, Dusk, Smoothstep(Elev, -12.0, -4.0));
				return NightLum;
			}

			double GroundLum(const Environment& E, GroundKind K)
			{
				return GroundLumBase(K) * Daylight(E);
			}

			StealthSample MakeSample(const DragonState& D, const Environment& E)
			{
				StealthSample S;
				const bool bAir = !D.bGrounded && !D.bSwimming;
				S.bAir = bAir;
				S.VelM = D.VelM;

				if (D.bSwimming) S.Size = 0.25;
				else if (D.bGrounded) S.Size = D.bCrouched ? 0.35 : 0.55;
				else S.Size = D.bHover ? 0.9 : 1.3;

				if (bAir) S.Motion = 0.85 + 0.15 * D.SpeedRatio;
				else S.Motion = 0.45 + 0.55 * Clamp(D.RunSpeed > 0.0 ? D.WalkSpeed / D.RunSpeed : 0.0, 0.0, 1.0);

				// The loudest continuous noise. Burst and turbo are flight flags; they are taken as given
				// (the flight model never sets them on the ground).
				double R = 0.0;
				if (bAir)
				{
					double Wings = NoiseWingBase + 160.0 * D.WingAmp * (1.0 - D.Glide);
					// Hanging in the air or clawing upward, the beat is the loudest thing on the moor.
					if ((D.bHover || D.VelM.Z > ClimbNoiseVz) && NoiseWingLabour > Wings) Wings = NoiseWingLabour;
					if (Wings > R) R = Wings;
				}
				if (D.bBurst && NoiseBurst > R) R = NoiseBurst;
				if (D.bTurbo && NoiseTurbo > R) R = NoiseTurbo;
				if (D.bGrounded && !D.bSwimming && !D.bCrouched)
				{
					const double Gait = D.WalkSpeed < 3.0 ? 0.0 : (D.WalkSpeed < 8.0 ? NoiseTrot : NoiseRun);
					if (Gait > R) R = Gait;
				}
				if (D.SinceSplashS < 1.0 && NoiseSplash > R) R = NoiseSplash;
				if (D.SinceSparkShotS < 1.0 && NoiseSparkShot > R) R = NoiseSparkShot;
				if (D.SinceHuffS < 1.0 && NoiseHuff > R) R = NoiseHuff;
				S.NoiseR = NoiseScale(E) * R;

				S.PosM = D.PosM + Vec3(0.0, 0.0, D.bSwimming ? 0.6 : 1.45);
				S.LightOn = D.LightOn;
				S.PlasmaGlow = D.PlasmaGlow;
				S.Wet = D.Wet;
				return S;
			}

			LosResult MarchLos(const TerrainQuery& T, const Environment& E, const Vec3& From, const Vec3& To, bool bBackground)
			{
				LosResult L;
				const Vec3 Delta = To - From;
				const double D = Delta.Length();

				int Steps = static_cast<int>(std::ceil(D / 5.0));
				if (Steps < 6) Steps = 6;
				if (Steps > 48) Steps = 48;
				const double Seg = D / Steps;
				double Trans = 1.0;

				for (int i = 1; i <= Steps - 1; ++i)
				{
					const double Tt = static_cast<double>(i) / Steps;
					const Vec3 P = From + Delta * Tt;
					const double G = T.HeightAt(P.X, P.Y);
					// The last 4 m before him get a graze tolerance: the line ends at his chest, and a
					// hump at his feet must not hide a dragon standing on it.
					if (G > P.Z + (D * (1.0 - Tt) < 4.0 ? 1.6 : 0.4))
					{
						L.Trans = 0.0;
						return L;
					}
					const double C = T.ForestAt(P.X, P.Y);
					if (C > 0.02)
					{
						const double Agl = P.Z - G;
						const double Top = 5.0 + 13.0 * C;
						if (Agl < Top)
						{
							const double K = Agl < 2.6 ? 0.06 : 0.12;
							Trans *= std::exp(-C * K * Seg);
							if (Trans < 0.02)
							{
								L.Trans = 0.0;
								return L;
							}
						}
					}
				}

				// Undergrowth round him: a dragon lying in the bracken is half hidden from every side.
				const double Cu = T.ForestAt(To.X, To.Y);
				if (Cu > 0.02 && To.Z - T.HeightAt(To.X, To.Y) < 2.6) Trans *= 1.0 - 0.5 * Cu;
				L.Trans = Trans;

				if (Trans > 0.0 && bBackground)
				{
					// A zero-length ray has no direction: he is in the observer's face, against the sky
					// straight ahead (never in the cases; it only keeps the maths finite).
					const Vec3 Dir = D > 1e-12 ? Delta * (1.0 / D) : Vec3(1.0, 0.0, 0.0);
					for (int j = 1; j <= 40; ++j)
					{
						const Vec3 Q = To + Dir * (BgStepM * j);
						if (T.HeightAt(Q.X, Q.Y) > Q.Z)
						{
							L.bBgSky = false;
							L.BgKind = T.GroundAt(Q.X, Q.Y);
							L.BgLum = GroundLum(E, L.BgKind);
							return L;
						}
					}
					L.bBgSky = true;
					L.BgLum = SkyLum(E, std::asin(Clamp(Dir.Z, -1.0, 1.0)), std::atan2(Dir.Y, Dir.X));
				}
				return L;
			}

			double Silhouette(double BgLum, double LightOn, double PlasmaGlow)
			{
				const double DLum = 0.05 * LightOn + 0.6 * PlasmaGlow;
				const double Den = BgLum > 0.08 ? BgLum : 0.08;
				return Clamp(std::fabs(BgLum - DLum) / Den, 0.05, 1.0);
			}

			SightTerms Sight(const Observer& O, const StealthSample& S, const LosResult& L, const Environment& E, const Tuning& T)
			{
				SightTerms R;
				const Vec3 ToS = S.PosM - O.EyeM;
				const double D = ToS.Length();
				R.D = D;
				R.Trans = L.Trans;

				const double Reach = (S.bAir ? SightAir : SightGround) * O.RoleSight * T.ReachMul;
				R.Reach = Reach;

				const double HearK = HeardK + (HeardNightK - HeardK) * Night01(E);
				const double Heard = (S.NoiseR > 0.0 && D < S.NoiseR) ? HearK * (1.0 - D / S.NoiseR) : 0.0;
				R.Heard = Heard;

				double Seen = 0.0;
				if (!(D >= Reach || O.Attention <= 0.0))
				{
					const double Range = Reach * (0.12 + 0.88 * S.LightOn) * Haze(E);
					R.Range = Range;

					const double Flat = ToS.Length2D();
					const double Off = std::fabs(WrapAngle(std::atan2(ToS.Y, ToS.X) - O.FacingYaw));
					const double ClearA = FovClear + (O.bKeen ? KeenClearAdd : 0.0);
					const double EdgeA = FovEdge + (O.bKeen ? KeenEdgeAdd : 0.0);
					double Fov = Off < ClearA ? 1.0 : (Off < EdgeA ? 0.35 * (1.0 - (Off - ClearA) / (EdgeA - ClearA)) : 0.0);

					const double Elev = std::atan2(S.PosM.Z - O.EyeM.Z, Flat);
					R.Elev = Elev;
					// A calm man scans the ground, not the sky; a dragon overhead is big and moving, so the
					// air loses less than the ground does.
					if (!O.bKeen && Elev > LookUp) Fov *= 1.0 - (S.bAir ? 0.5 : 0.7) * Smoothstep(Elev, LookUp, LookUpEnd);
					// Right behind him, he hears it breathe.
					if (D < 5.0 && Fov < 0.5) Fov = 0.5;
					R.Fov = Fov;

					const double Dazzle = (IsDark(E) && S.LightOn < 0.3 && O.OwnLight > 0.55) ? FireDazzleK : 1.0;
					R.Dazzle = Dazzle;

					double SunDazzle = 1.0;
					if (E.SunElevDeg > 0.0 && D > 1e-12)
					{
						const Vec3 SunDir = PcDirOf(E.SunElevDeg * PcDegToRad, E.SunAzRad);
						if (PcAngleBetween(ToS * (1.0 / D), SunDir) < SunDazzleDeg * PcDegToRad) SunDazzle = SunDazzleK;
					}
					R.SunDazzle = SunDazzle;

					if (L.Trans > 0.0 && D < Range && Fov > 0.0)
					{
						const double Near = D < 10.0 ? 1.0 : std::pow(std::fmax(0.0, 1.0 - (D - 10.0) / (Range - 10.0)), S.bAir ? 1.0 : 1.4);
						R.Near = Near;
						const double Sil = Silhouette(L.BgLum, S.LightOn, S.PlasmaGlow);
						R.Silhouette = Sil;
						Seen = Sil * Fov * Near * S.Size * S.Motion * L.Trans * Dazzle * SunDazzle;
					}
					// A lightning flash shows him to everyone in reach who faces him and has a line.
					if (E.bLightning)
					{
						const double Flash = Fov * S.Size * L.Trans;
						if (Flash > Seen) Seen = Flash;
					}
				}
				R.Seen = Seen;
				R.Vis = (SeenK * Seen + Heard * (L.Trans > 0.0 ? 1.0 : HeardNoLosK)) * O.Attention;
				return R;
			}

			bool StepAwareness(double& Aware, double Vis, double Dt, bool bAlert, const Tuning& T)
			{
				const bool bSees = Vis > SeesThreshold;
				Aware += (Vis * T.Rate - (bSees ? 0.0 : (bAlert ? Forget * ForgetAlertK : Forget))) * Dt;
				Aware = Clamp(Aware, 0.0, AwareMax);
				return bSees;
			}

			double Exposure(const StealthSample& S, double ForestAtDragon, double AglM)
			{
				const double Cover = (ForestAtDragon > 0.02 && AglM < 2.6) ? 0.5 * ForestAtDragon : 0.0;
				const double SizeK = S.Size / 0.55 < 1.0 ? S.Size / 0.55 : 1.0;
				return Clamp(S.LightOn * SizeK * (0.5 + 0.5 * S.Motion) * (1.0 - Cover), 0.0, 1.0);
			}

			// --- the reference cases -------------------------------------------------------------

			double CaseTerrain::HeightAt(double X, double Y) const
			{
				(void)Y;   // the cases' terrain is a function of x alone
				double H = Base + SlopeX * X;
				for (const Ridge& R : Ridges)
				{
					const double K = 1.0 - std::fabs(X - R.X) / R.W;
					if (K > 0.0) H += R.H * K;
				}
				return H;
			}

			double CaseTerrain::ForestAt(double X, double Y) const
			{
				(void)Y;
				double C = 0.0;
				for (const Band& B : Forest)
				{
					if (X >= B.X0 && X <= B.X1 && B.C > C) C = B.C;
				}
				return C;
			}

			GroundKind CaseTerrain::GroundAt(double X, double Y) const
			{
				(void)X;
				(void)Y;
				return Kind;
			}

			const char* GroundKindName(GroundKind K)
			{
				const int I = static_cast<int>(K);
				return (I >= 0 && I < static_cast<int>(GroundKind::Count)) ? PcGroundNames[I] : "?";
			}

			bool GroundKindFromName(const std::string& Name, GroundKind& Out)
			{
				for (int i = 0; i < static_cast<int>(GroundKind::Count); ++i)
				{
					if (Name == PcGroundNames[i])
					{
						Out = static_cast<GroundKind>(i);
						return true;
					}
				}
				if (Name == "seaglitter") { Out = GroundKind::SeaGlitter; return true; }
				return false;
			}

			bool ParseCases(const Json& Root, std::vector<Case>& Out, std::string* OutError)
			{
				Out.clear();
				if (!Root.IsObject()) return PcFail(OutError, "perception_cases: not an object");
				const Json* Cases = Root.Find("cases");
				if (!Cases || !Cases->IsArray()) return PcFail(OutError, "perception_cases: 'cases' must be an array");

				std::vector<Case> Parsed;
				Parsed.reserve(Cases->Size());
				for (size_t i = 0; i < Cases->Size(); ++i)
				{
					const Json& J = Cases->At(i);
					std::string Ctx = "cases[" + std::to_string(i) + "]";
					if (!J.IsObject()) return PcFail(OutError, Ctx + " must be an object");

					Case C;
					const Json* Name = J.Find("name");
					if (!Name || !Name->IsString() || Name->AsString().empty()) return PcFail(OutError, Ctx + ".name must be a non-empty string");
					C.Name = Name->AsString();
					Ctx += " (" + C.Name + ")";

					const Json* Sub = nullptr;
					if (!PcObj(J, "terrain", Sub, Ctx, OutError)) return false;
					if (Sub && !PcParseTerrain(*Sub, C.Terrain, Ctx + ".terrain", OutError)) return false;
					if (!PcObj(J, "env", Sub, Ctx, OutError)) return false;
					if (Sub && !PcParseEnv(*Sub, C.Env, Ctx + ".env", OutError)) return false;
					if (!PcObj(J, "obs", Sub, Ctx, OutError)) return false;
					if (Sub && !PcParseObs(*Sub, C.Obs, Ctx + ".obs", OutError)) return false;
					if (!PcObj(J, "dragon", Sub, Ctx, OutError)) return false;
					if (Sub && !PcParseDragon(*Sub, C, Ctx + ".dragon", OutError)) return false;

					if (const Json* Diff = J.Find("difficulty"))
					{
						if (!Diff->IsString() || !PcDifficultyFromName(Diff->AsString(), C.Diff))
						{
							return PcFail(OutError, Ctx + ".difficulty must be gentle, watchful, relentless or custom");
						}
					}
					Parsed.push_back(C);
				}
				Out.swap(Parsed);
				return true;
			}

			CaseResult RunCase(const Case& C)
			{
				CaseResult R;
				R.Name = C.Name;
				const Tuning T = TuningFor(C.Diff);
				R.Los = MarchLos(C.Terrain, C.Env, C.Obs.EyeM, C.Dragon.PosM, true);
				R.Terms = Sight(C.Obs, C.Dragon, R.Los, C.Env, T);
				double Aware = 0.0;
				for (int i = 0; i < 10; ++i) StepAwareness(Aware, R.Terms.Vis, 0.1, false, T);
				R.Aware1s = Aware;
				R.Exposure = Exposure(C.Dragon, C.DragonForestAt, C.DragonAgl);
				return R;
			}

			std::string FormatRow(const CaseResult& R)
			{
				std::string Row = "case=" + R.Name;
				PcAppend(Row, "trans", R.Los.Trans);
				Row += " bg=";
				Row += R.Los.bBgSky ? "sky" : GroundKindName(R.Los.BgKind);
				PcAppend(Row, "bgLum", R.Los.BgLum);
				PcAppend(Row, "sil", R.Terms.Silhouette);
				PcAppend(Row, "range", R.Terms.Range);
				PcAppend(Row, "fov", R.Terms.Fov);
				PcAppend(Row, "near", R.Terms.Near);
				PcAppend(Row, "heard", R.Terms.Heard);
				PcAppend(Row, "seen", R.Terms.Seen);
				PcAppend(Row, "vis", R.Terms.Vis);
				PcAppend(Row, "aware1s", R.Aware1s);
				PcAppend(Row, "exposure", R.Exposure);
				return Row;
			}
		}
	}
}
