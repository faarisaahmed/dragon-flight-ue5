#include "Core/DragonStickWallCore.h"

#include "Core/DragonJson.h"

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <map>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Wall
		{
			namespace
			{
				const char* const DoctrineIds[] = { "lantern_season", "curtains", "bracketing", "hides_and_straw", "dawn_raid", "lures_and_silver" };
				const char* const SignNames[] = { "sighting", "landing", "eating", "sleeping", "perch", "drinking", "low_pass", "fast_pass",
					"roll", "spark", "snuffed", "net_burnt", "escaped", "tracks" };
				const char* const HeatNames[] = { "glimpse", "sighted", "spark_heard", "gear_destroyed", "structure_destroyed", "livestock_taken",
					"beacon_lit", "escaped", "lost_him", "goodwill" };
				static_assert(sizeof(DoctrineIds) / sizeof(DoctrineIds[0]) == static_cast<size_t>(Doctrine::Count), "doctrine ids");
				static_assert(sizeof(SignNames) / sizeof(SignNames[0]) == static_cast<size_t>(Sign::Count), "sign names");
				static_assert(sizeof(HeatNames) / sizeof(HeatNames[0]) == static_cast<size_t>(HeatEvent::Count), "heat names");

				/** Counts scale with the difficulty but never below 1. */
				int Scaled(int N, double Mul) { const int V = static_cast<int>(std::ceil(N * Mul - 1e-9)); return V < 1 ? 1 : V; }

				bool WFail(std::string* OutError, const std::string& Msg) { if (OutError) *OutError = Msg; return false; }
				bool WNum(const Json& O, const char* Key, double& Out, std::string* OutError)
				{
					const Json* V = O.Find(Key);
					if (!V) return true;
					if (!V->IsNumber() || !std::isfinite(V->AsNumber())) return WFail(OutError, std::string("Hunt.wall.") + Key + " must be a number");
					Out = V->AsNumber();
					return true;
				}
				double HourOf(double T) { double H = std::fmod(T, HoursPerDay); if (H < 0.0) H += HoursPerDay; return H; }
			}

			const char* DoctrineId(Doctrine D) { return D < Doctrine::Count ? DoctrineIds[static_cast<int>(D)] : "none"; }
			bool DoctrineFromId(const std::string& Id, Doctrine& Out)
			{
				for (int i = 0; i < static_cast<int>(Doctrine::Count); ++i)
					if (Id == DoctrineIds[i]) { Out = static_cast<Doctrine>(i); return true; }
				return false;
			}
			const char* SignName(Sign S) { return S < Sign::Count ? SignNames[static_cast<int>(S)] : "none"; }
			const char* HeatEventName(HeatEvent E) { return E < HeatEvent::Count ? HeatNames[static_cast<int>(E)] : "none"; }

			Params ParamsFor(Difficulty D)
			{
				Params P;
				switch (D)
				{
				case Difficulty::Gentle:
					P.HeatGain = 0.8; P.HeatDecay = 1.5; P.ThresholdMul = 1.5; P.HuntCooldownMul = 1.5; P.HuntHeatGate = 3.5;
					P.HoundSpeedMul = 0.85; P.ScentMul = 0.8;
					break;
				case Difficulty::Relentless:
					P.HeatGain = 1.2; P.HeatDecay = 0.7; P.ThresholdMul = 0.6; P.HuntCooldownMul = 0.7; P.HuntHeatGate = 2.5;
					P.HoundSpeedMul = 1.1; P.ScentMul = 1.2;
					break;
				default: break;   // Watchful and Custom: the table's middle column
				}
				return P;
			}

			bool Stick::operator==(const Stick& O) const
			{
				return T == O.T && X == O.X && Y == O.Y && AglM == O.AglM && What == O.What && Island == O.Island && bNight == O.bNight && bFalse == O.bFalse;
			}
			bool DoctrineState::operator==(const DoctrineState& O) const
			{
				return bUnlocked == O.bUnlocked && ThresholdT == O.ThresholdT && ArriveT == O.ArriveT && bArrived == O.bArrived && bHeld == O.bHeld;
			}

			// --- inputs ----------------------------------------------------------------------------------

			void StickWall::Record(Sign What, double T, double S, const Vec3& PosM, double AglM, const std::string& Island, bool bNight, bool bWitnessed)
			{
				if (!bWitnessed || What >= Sign::Count || !std::isfinite(T) || !std::isfinite(PosM.X) || !std::isfinite(PosM.Y)) return;
				// One stick per sighting, not per frame: the repeated kinds wait 90 s per island (play time).
				if (What == Sign::Sighting || What == Sign::LowPass || What == Sign::FastPass || What == Sign::Spark || What == Sign::Tracks)
				{
					std::map<std::string, double>& Last = LastGlimpseS;   // shared table, keyed by island + kind
					const std::string Key = Island + "#" + SignName(What);
					const auto It = Last.find(Key);
					if (It != Last.end() && S - It->second < 90.0) return;
					Last[Key] = S;
				}
				Stick K;
				K.T = T; K.X = PosM.X; K.Y = PosM.Y; K.AglM = AglM; K.What = What; K.Island = Island; K.bNight = bNight;
				Sticks.push_back(K);
				if (Sticks.size() > MaxSticks) Sticks.erase(Sticks.begin());
				LastStickT = T;

				int I = 0, J = 0;
				if (HabitCellOf(PosM.X, PosM.Y, I, J))
				{
					double Add = 0.0;
					switch (What)
					{
					case Sign::Landing: Add = 1.0; break;
					case Sign::Eating: Add = 1.5; break;
					case Sign::Sleeping: Add = 3.0; break;
					case Sign::Perch: Add = 0.5; break;
					case Sign::Drinking: Add = 0.5; break;
					case Sign::Tracks: Add = 0.5; break;
					default: break;
					}
					float& C = HabitCells[static_cast<size_t>(J) * HabitRes + I];
					C = static_cast<float>(std::min(99.0, C + Add));
					if (What == Sign::Sleeping) ++SleepCells[J * HabitRes + I];
				}
				if ((What == Sign::LowPass || What == Sign::FastPass) && std::fabs(PosM.X) < HalfExtentM && std::fabs(PosM.Y) < HalfExtentM)
				{
					const int FI = std::min(FlywayRes - 1, std::max(0, static_cast<int>((PosM.X + HalfExtentM) / FlywayCellM)));
					const int FJ = std::min(FlywayRes - 1, std::max(0, static_cast<int>((PosM.Y + HalfExtentM) / FlywayCellM)));
					++FlywayCells[static_cast<size_t>(FJ) * FlywayRes + FI];
				}
				Recount();
				Push(Event::Kind::Stick, Doctrine::Count, T, Island, static_cast<int>(What), SignName(What));
			}

			void StickWall::RecordFalse(Sign What, double T, const Vec3& PosM, double AglM, const std::string& Island, bool bNight)
			{
				if (What >= Sign::Count || !std::isfinite(T) || !std::isfinite(PosM.X) || !std::isfinite(PosM.Y)) return;
				Stick K;
				K.T = T; K.X = PosM.X; K.Y = PosM.Y; K.AglM = AglM; K.What = What; K.Island = Island; K.bNight = bNight; K.bFalse = true;
				Sticks.push_back(K);
				if (Sticks.size() > MaxSticks) Sticks.erase(Sticks.begin());
				int I = 0, J = 0;
				if (HabitCellOf(PosM.X, PosM.Y, I, J))
				{
					const double Add = What == Sign::Sleeping ? 3.0 : What == Sign::Eating ? 1.5 : What == Sign::Sighting ? 0.5 : 1.0;
					float& C = HabitCells[static_cast<size_t>(J) * HabitRes + I];
					C = static_cast<float>(std::min(99.0, C + Add));
				}
				if ((What == Sign::LowPass || What == Sign::FastPass || What == Sign::Sighting) && std::fabs(PosM.X) < HalfExtentM && std::fabs(PosM.Y) < HalfExtentM)
				{
					const int FI = std::min(FlywayRes - 1, std::max(0, static_cast<int>((PosM.X + HalfExtentM) / FlywayCellM)));
					const int FJ = std::min(FlywayRes - 1, std::max(0, static_cast<int>((PosM.Y + HalfExtentM) / FlywayCellM)));
					++FlywayCells[static_cast<size_t>(FJ) * FlywayRes + FI];
				}
				Recount();
				Push(Event::Kind::Stick, Doctrine::Count, T, Island, static_cast<int>(What), std::string("false_") + SignName(What));
			}

			void StickWall::AddHeat(const std::string& Island, HeatEvent E, double S)
			{
				if (Island.empty() || E >= HeatEvent::Count) return;
				double D = 0.0;
				switch (E)
				{
				case HeatEvent::Glimpse:
				{
					const auto It = LastGlimpseS.find(Island);
					if (It != LastGlimpseS.end() && S - It->second < 60.0) return;
					LastGlimpseS[Island] = S;
					D = 0.3;
					break;
				}
				case HeatEvent::Sighted: D = 1.0; break;
				case HeatEvent::SparkHeard:
				{
					const auto It = LastSparkS.find(Island);
					if (It != LastSparkS.end() && S - It->second < 30.0) return;
					LastSparkS[Island] = S;
					D = 0.2;
					break;
				}
				case HeatEvent::GearDestroyed:
				{
					std::vector<double>& G = GearS[Island];
					G.erase(std::remove_if(G.begin(), G.end(), [S](double X) { return S - X >= 60.0; }), G.end());
					if (G.size() >= 3) return;   // 0.4 each, <= 1.2 per minute
					G.push_back(S);
					D = 0.4;
					break;
				}
				case HeatEvent::StructureDestroyed: D = 1.0; break;
				case HeatEvent::LivestockTaken: D = 0.7; break;
				case HeatEvent::BeaconLit: D = 1.5; break;
				case HeatEvent::Escaped: D = 2.0; break;
				case HeatEvent::LostHim: D = 0.1; break;
				case HeatEvent::Goodwill: D = -0.5; break;
				default: break;
				}
				if (D > 0.0) D *= P.HeatGain;
				double& H = Heat[Island];
				const int Before = static_cast<int>(std::floor(H));
				H = Clamp(H + D, 0.0, MaxHeat);
				const int After = static_cast<int>(std::floor(H));
				if (After != Before) Push(Event::Kind::HeatTier, Doctrine::Count, LastTickT, Island, After, HeatEventName(E));
			}

			void StickWall::Tick(double T, const std::string& DragonIsland, bool bNight)
			{
				if (!std::isfinite(T)) return;
				if (LastTickT < 0.0) { LastTickT = T; LastHabitDayT = T; LastDragonIsland = DragonIsland; }
				const double DT = Clamp(T - LastTickT, 0.0, 24.0 * 60.0);
				if (DT > 0.0)
				{
					// Heat: -0.35 per game hour unseen on that island; x2 at night when he is elsewhere. On his own
					// island it decays only while no stick was cut there within the hour (he is there, unseen).
					for (auto& KV : Heat)
					{
						const bool bHere = KV.first == DragonIsland;
						if (bHere && LastStickT >= 0.0 && T - LastStickT < 1.0) continue;
						const double Rate = 0.35 * P.HeatDecay * (!bHere && bNight ? 2.0 : 1.0);
						const int Before = static_cast<int>(std::floor(KV.second));
						KV.second = std::max(0.0, KV.second - Rate * DT);
						const int After = static_cast<int>(std::floor(KV.second));
						if (After != Before) Push(Event::Kind::HeatTier, Doctrine::Count, T, KV.first, After, "decay");
					}
					// The habit map forgets 10 % a game day (whole days; a long sleep forgets several at once).
					const double Days = std::floor((T - LastHabitDayT) / HoursPerDay);
					if (Days >= 1.0)
					{
						const float K = static_cast<float>(std::pow(0.9, Days));
						for (float& C : HabitCells) if (C > 0.f) { C *= K; if (C < 0.005f) C = 0.f; }
						LastHabitDayT += Days * HoursPerDay;
					}
				}
				LastTickT = std::max(LastTickT, T);
				LastDragonIsland = DragonIsland;
				R.UnseenDays = (StoryReach >= 1 && WatchSinceT >= 0.0) ? std::max(0.0, (T - std::max(LastStickT, WatchSinceT)) / HoursPerDay) : 0.0;

				// Doctrines: only once the Tíund keeps a wall (Reach >= 1).
				if (StoryReach < 1) return;
				for (int i = 0; i < static_cast<int>(Doctrine::Count); ++i)
				{
					const Doctrine D = static_cast<Doctrine>(i);
					DoctrineState& S = Docs[i];
					if (!S.bUnlocked && Crossed(D))
					{
						S.bUnlocked = true;
						S.ThresholdT = T;
						if (D == Doctrine::DawnRaid && !bDawnRaidUnlocked)
						{
							S.bHeld = true;
							Push(Event::Kind::Held, D, T, "", 0, "locked until after Ch VIII");
						}
						else
						{
							S.ArriveT = T + DoctrineDelayHours;
							Push(Event::Kind::Threshold, D, T, "", 0, "");
						}
					}
					if (S.bUnlocked && !S.bArrived && !S.bHeld && S.ArriveT >= 0.0 && T >= S.ArriveT)
					{
						S.bArrived = true;
						Push(Event::Kind::Arrived, D, T, "", 0, "");
					}
				}
			}

			void StickWall::SetHeat(const std::string& Island, double H)
			{
				if (Island.empty() || !std::isfinite(H)) return;
				Heat[Island] = Clamp(H, 0.0, MaxHeat);
			}

			void StickWall::SetStoryReach(int Tier)
			{
				Tier = Tier < 0 ? 0 : (Tier > 4 ? 4 : Tier);
				if (Tier == StoryReach) return;
				StoryReach = Tier;
				if (Tier >= 1 && WatchSinceT < 0.0) WatchSinceT = LastTickT >= 0.0 ? LastTickT : 0.0;
				Push(Event::Kind::Reach, Doctrine::Count, LastTickT, "", Tier, "");
			}

			void StickWall::SetDawnRaidUnlocked(bool bUnlocked)
			{
				if (bDawnRaidUnlocked == bUnlocked) return;
				bDawnRaidUnlocked = bUnlocked;
				DoctrineState& S = Docs[static_cast<int>(Doctrine::DawnRaid)];
				if (bUnlocked && S.bHeld)
				{
					// The threshold held back: the news leaves now and lands two days on.
					S.bHeld = false;
					S.ArriveT = std::max(LastTickT, 0.0) + DoctrineDelayHours;
					Push(Event::Kind::Released, Doctrine::DawnRaid, LastTickT, "", 0, "");
				}
			}

			void StickWall::DebugArrive(Doctrine D, double T)
			{
				if (D >= Doctrine::Count) return;
				DoctrineState& S = Docs[static_cast<int>(D)];
				S.bUnlocked = true;
				S.bHeld = false;
				S.ThresholdT = T - DoctrineDelayHours;
				S.ArriveT = T;
				if (!S.bArrived) { S.bArrived = true; Push(Event::Kind::Arrived, D, T, "", 0, "debug"); }
			}

			void StickWall::Reset()
			{
				const Params KeepP = P;
				const Thresholds KeepTh = Th;
				*this = StickWall();
				P = KeepP;
				Th = KeepTh;
			}

			void StickWall::MarkPresence(const std::string& Island) { if (!Island.empty()) Presence[Island] = true; }

			// --- queries ---------------------------------------------------------------------------------

			double StickWall::GetHeat(const std::string& Island) const
			{
				const auto It = Heat.find(Island);
				return It == Heat.end() ? 0.0 : It->second;
			}

			int StickWall::HeatTier(const std::string& Island) const
			{
				return static_cast<int>(std::floor(Clamp(GetHeat(Island), 0.0, MaxHeat)));
			}

			int StickWall::ReachAt(const std::string& Island) const
			{
				if (StoryReach <= 0) return 0;
				bool bThere = GetHeat(Island) >= 1.0 || Presence.count(Island) > 0;
				for (size_t i = 0; !bThere && i < Sticks.size(); ++i) bThere = Sticks[i].Island == Island && !Sticks[i].bFalse;
				return bThere ? StoryReach : StoryReach - 1;
			}

			bool StickWall::HabitCellOf(double XM, double YM, int& OutI, int& OutJ)
			{
				if (!std::isfinite(XM) || !std::isfinite(YM)) return false;
				const double U = (XM + HalfExtentM) / HabitCellM, V = (YM + HalfExtentM) / HabitCellM;
				if (U < 0.0 || V < 0.0 || U >= HabitRes || V >= HabitRes) return false;
				OutI = static_cast<int>(U);
				OutJ = static_cast<int>(V);
				return true;
			}

			Vec3 StickWall::HabitCellCentre(int I, int J)
			{
				return Vec3(-HalfExtentM + (I + 0.5) * HabitCellM, -HalfExtentM + (J + 0.5) * HabitCellM, 0.0);
			}

			void StickWall::TopHabitCells(int N, std::vector<int>& OutCells, double MinScore) const
			{
				OutCells.clear();
				if (N <= 0) return;
				std::vector<std::pair<float, int>> Best;
				for (int k = 0; k < static_cast<int>(HabitCells.size()); ++k)
					if (HabitCells[k] >= MinScore) Best.push_back(std::make_pair(HabitCells[k], k));
				std::sort(Best.begin(), Best.end(), [](const std::pair<float, int>& A, const std::pair<float, int>& B)
					{ return A.first != B.first ? A.first > B.first : A.second < B.second; });
				for (size_t i = 0; i < Best.size() && static_cast<int>(i) < N; ++i) OutCells.push_back(Best[i].second);
			}

			void StickWall::Recount()
			{
				Reading N;
				N.UnseenDays = R.UnseenDays;
				int Hours[24] = {};
				for (const Stick& K : Sticks)
				{
					if (K.bFalse) { ++N.Fouled; continue; }
					++N.Sticks;
					if (K.bNight) ++N.NightSticks;
					if (K.What == Sign::LowPass || K.What == Sign::FastPass) ++N.LowOrFast;
					if (K.What == Sign::Roll) ++N.Rolls;
					if (K.What == Sign::Spark) ++N.Sparks;
					++Hours[static_cast<int>(HourOf(K.T)) % 24];
				}
				N.NightFrac = N.Sticks > 0 ? static_cast<double>(N.NightSticks) / N.Sticks : 0.0;
				for (int C : FlywayCells) N.TopFlywayCount = std::max(N.TopFlywayCount, C);
				for (const auto& KV : SleepCells) if (KV.second > N.RoostSleeps) { N.RoostSleeps = KV.second; N.RoostCell = KV.first; }
				int BestH = 0;
				for (int h = 0; h < 24; ++h) if (Hours[h] > BestH) { BestH = Hours[h]; N.FavouredHour = h; }
				R = N;
			}

			bool StickWall::Crossed(Doctrine D) const { return Progress(D) >= 1.0 - 1e-9; }

			double StickWall::Progress(Doctrine D) const
			{
				const double M = P.ThresholdMul;
				auto Ratio = [](double Have, double Need) { return Need <= 0.0 ? 1.0 : std::min(1.5, Have / Need); };
				switch (D)
				{
				case Doctrine::LanternSeason:
					return std::min(Ratio(R.Sticks, Scaled(Th.LanternSticks, M)), Ratio(R.NightFrac, Th.LanternNight));
				case Doctrine::Curtains:
					return std::min(Ratio(R.LowOrFast, Scaled(Th.CurtainsPasses, M)), Ratio(R.TopFlywayCount, Scaled(Th.CurtainsFlyway, M)));
				case Doctrine::Bracketing: return Ratio(R.Rolls, Scaled(Th.BracketingRolls, M));
				case Doctrine::HidesAndStraw: return Ratio(R.Sparks, Scaled(Th.HidesSparks, M));
				case Doctrine::DawnRaid: return Ratio(R.RoostSleeps, Scaled(Th.DawnRoost, M));
				case Doctrine::LuresAndSilver:
					return std::min(Ratio(R.Sticks, Scaled(Th.LuresMinSticks, M)), Ratio(R.UnseenDays, Th.LuresUnseenDays * M));
				default: return 0.0;
				}
			}

			std::vector<Event> StickWall::TakeEvents()
			{
				std::vector<Event> Out;
				Out.swap(Events);
				return Out;
			}

			void StickWall::Push(Event::Kind K, Doctrine D, double T, const std::string& Island, int Value, const std::string& Text)
			{
				if (Events.size() > 256) Events.erase(Events.begin());   // a game that never drains (tests) stays small
				Event E;
				E.What = K; E.Doc = D; E.T = T; E.Island = Island; E.Value = Value; E.Text = Text;
				Events.push_back(E);
			}

			// --- save ------------------------------------------------------------------------------------

			Json StickWall::ToJson() const
			{
				Json J = Json::MakeObject();
				Json H = Json::MakeObject();
				for (const auto& KV : Heat) H.Set(KV.first, KV.second);
				J.Set("heat", H);
				J.Set("reach", StoryReach);
				J.Set("dawnRaid", bDawnRaidUnlocked);
				J.Set("lastT", LastTickT);
				J.Set("habitDayT", LastHabitDayT);
				J.Set("lastStickT", LastStickT);
				J.Set("watchSince", WatchSinceT);
				Json Pr = Json::MakeArray();
				for (const auto& KV : Presence) if (KV.second) Pr.Push(Json(KV.first));
				J.Set("presence", Pr);
				Json Sk = Json::MakeArray();
				for (const Stick& K : Sticks)
				{
					Json A = Json::MakeArray();
					A.Push(Json(K.T)); A.Push(Json(K.X)); A.Push(Json(K.Y)); A.Push(Json(K.AglM));
					A.Push(Json(static_cast<int>(K.What))); A.Push(Json(K.Island)); A.Push(Json(K.bNight)); A.Push(Json(K.bFalse));
					Sk.Push(A);
				}
				J.Set("sticks", Sk);
				Json Hb = Json::MakeArray();
				for (int k = 0; k < static_cast<int>(HabitCells.size()); ++k)
					if (HabitCells[k] > 0.f) { Json A = Json::MakeArray(); A.Push(Json(k)); A.Push(Json(static_cast<double>(HabitCells[k]))); Hb.Push(A); }
				J.Set("habit", Hb);
				Json Fw = Json::MakeArray();
				for (int k = 0; k < static_cast<int>(FlywayCells.size()); ++k)
					if (FlywayCells[k] > 0) { Json A = Json::MakeArray(); A.Push(Json(k)); A.Push(Json(FlywayCells[k])); Fw.Push(A); }
				J.Set("flyway", Fw);
				Json Sl = Json::MakeArray();
				for (const auto& KV : SleepCells) { Json A = Json::MakeArray(); A.Push(Json(KV.first)); A.Push(Json(KV.second)); Sl.Push(A); }
				J.Set("sleep", Sl);
				Json Dc = Json::MakeObject();
				for (int i = 0; i < static_cast<int>(Doctrine::Count); ++i)
				{
					const DoctrineState& S = Docs[i];
					if (!S.bUnlocked) continue;
					Json O = Json::MakeObject();
					O.Set("t", S.ThresholdT);
					O.Set("arrive", S.ArriveT);
					O.Set("arrived", S.bArrived);
					O.Set("held", S.bHeld);
					Dc.Set(DoctrineIds[i], O);
				}
				J.Set("doctrines", Dc);
				return J;
			}

			bool StickWall::FromJson(const Json& J, StickWall& Out, std::string* OutError)
			{
				if (!J.IsObject()) return WFail(OutError, "Hunt.wall: not an object");
				StickWall W;
				W.P = Out.P;
				W.Th = Out.Th;
				if (const Json* H = J.Find("heat"))
				{
					if (!H->IsObject()) return WFail(OutError, "Hunt.wall.heat must be an object");
					for (size_t i = 0; i < H->Size(); ++i)
					{
						const Json& V = H->ValueAt(i);
						if (!V.IsNumber() || !std::isfinite(V.AsNumber())) return WFail(OutError, "Hunt.wall.heat." + H->KeyAt(i) + " must be a number");
						W.Heat[H->KeyAt(i)] = Clamp(V.AsNumber(), 0.0, MaxHeat);
					}
				}
				double Reach = 0.0;
				if (!WNum(J, "reach", Reach, OutError)) return false;
				W.StoryReach = static_cast<int>(Clamp(Reach, 0.0, 4.0));
				if (const Json* D = J.Find("dawnRaid"))
				{
					if (!D->IsBool()) return WFail(OutError, "Hunt.wall.dawnRaid must be true or false");
					W.bDawnRaidUnlocked = D->AsBool();
				}
				if (!WNum(J, "lastT", W.LastTickT, OutError)) return false;
				if (!WNum(J, "habitDayT", W.LastHabitDayT, OutError)) return false;
				if (!WNum(J, "lastStickT", W.LastStickT, OutError)) return false;
				if (!WNum(J, "watchSince", W.WatchSinceT, OutError)) return false;
				if (const Json* Pr = J.Find("presence"))
				{
					if (!Pr->IsArray()) return WFail(OutError, "Hunt.wall.presence must be an array");
					for (size_t i = 0; i < Pr->Size(); ++i) if (Pr->At(i).IsString()) W.Presence[Pr->At(i).AsString()] = true;
				}
				if (const Json* Sk = J.Find("sticks"))
				{
					if (!Sk->IsArray()) return WFail(OutError, "Hunt.wall.sticks must be an array");
					for (size_t i = 0; i < Sk->Size(); ++i)
					{
						const Json& A = Sk->At(i);
						if (!A.IsArray() || A.Size() < 8 || !A.At(0).IsNumber() || !A.At(1).IsNumber() || !A.At(2).IsNumber() || !A.At(3).IsNumber()
							|| !A.At(4).IsNumber() || !A.At(5).IsString() || !A.At(6).IsBool() || !A.At(7).IsBool())
							return WFail(OutError, "Hunt.wall.sticks[" + std::to_string(i) + "] must be [t,x,y,agl,what,island,night,false]");
						const int64_t What = A.At(4).AsInt();
						if (What < 0 || What >= static_cast<int64_t>(Sign::Count)) return WFail(OutError, "Hunt.wall.sticks[" + std::to_string(i) + "]: unknown sign");
						Stick K;
						K.T = A.At(0).AsNumber(); K.X = A.At(1).AsNumber(); K.Y = A.At(2).AsNumber(); K.AglM = A.At(3).AsNumber();
						K.What = static_cast<Sign>(What); K.Island = A.At(5).AsString(); K.bNight = A.At(6).AsBool(); K.bFalse = A.At(7).AsBool();
						if (W.Sticks.size() < MaxSticks) W.Sticks.push_back(K);
					}
				}
				auto Cells = [&](const char* Key, int Size, auto&& Put) -> bool
				{
					const Json* L = J.Find(Key);
					if (!L) return true;
					if (!L->IsArray()) return WFail(OutError, std::string("Hunt.wall.") + Key + " must be an array");
					for (size_t i = 0; i < L->Size(); ++i)
					{
						const Json& A = L->At(i);
						if (!A.IsArray() || A.Size() < 2 || !A.At(0).IsNumber() || !A.At(1).IsNumber()) return WFail(OutError, std::string("Hunt.wall.") + Key + " entries must be [cell, value]");
						const int64_t K = A.At(0).AsInt();
						if (K < 0 || K >= Size) return WFail(OutError, std::string("Hunt.wall.") + Key + ": cell out of range");
						Put(static_cast<int>(K), A.At(1).AsNumber());
					}
					return true;
				};
				if (!Cells("habit", HabitRes * HabitRes, [&](int K, double V) { W.HabitCells[K] = static_cast<float>(Clamp(V, 0.0, 99.0)); })) return false;
				if (!Cells("flyway", FlywayRes * FlywayRes, [&](int K, double V) { W.FlywayCells[K] = static_cast<int>(std::max(0.0, V)); })) return false;
				if (!Cells("sleep", HabitRes * HabitRes, [&](int K, double V) { W.SleepCells[K] = static_cast<int>(std::max(0.0, V)); })) return false;
				if (const Json* Dc = J.Find("doctrines"))
				{
					if (!Dc->IsObject()) return WFail(OutError, "Hunt.wall.doctrines must be an object");
					for (size_t i = 0; i < Dc->Size(); ++i)
					{
						Doctrine D;
						if (!DoctrineFromId(Dc->KeyAt(i), D)) return WFail(OutError, "Hunt.wall.doctrines: unknown '" + Dc->KeyAt(i) + "'");
						const Json& O = Dc->ValueAt(i);
						if (!O.IsObject()) return WFail(OutError, "Hunt.wall.doctrines." + Dc->KeyAt(i) + " must be an object");
						DoctrineState& S = W.Docs[static_cast<int>(D)];
						S.bUnlocked = true;
						S.ThresholdT = O.Get("t").AsNumber(-1.0);
						S.ArriveT = O.Get("arrive").AsNumber(-1.0);
						S.bArrived = O.Get("arrived").AsBool(false);
						S.bHeld = O.Get("held").AsBool(false);
					}
				}
				W.Recount();
				W.R.UnseenDays = (W.StoryReach >= 1 && W.WatchSinceT >= 0.0 && W.LastTickT >= 0.0)
					? std::max(0.0, (W.LastTickT - std::max(W.LastStickT, W.WatchSinceT)) / HoursPerDay) : 0.0;
				Out = W;
				return true;
			}

			bool StickWall::SameState(const StickWall& O) const
			{
				if (Heat != O.Heat || Sticks != O.Sticks || HabitCells != O.HabitCells || FlywayCells != O.FlywayCells || SleepCells != O.SleepCells) return false;
				if (StoryReach != O.StoryReach || bDawnRaidUnlocked != O.bDawnRaidUnlocked || Presence != O.Presence) return false;
				if (LastTickT != O.LastTickT || LastStickT != O.LastStickT || WatchSinceT != O.WatchSinceT || LastHabitDayT != O.LastHabitDayT) return false;
				for (int i = 0; i < static_cast<int>(Doctrine::Count); ++i) if (!(Docs[i] == O.Docs[i])) return false;
				return true;
			}

			// --- free roam -------------------------------------------------------------------------------

			FreeRoamDecision PlanFreeRoam(const FreeRoamInput& In, const Params& P)
			{
				FreeRoamDecision D;
				D.Hounds = (In.Reach >= 2 || In.Heat >= 4.0) ? 3 : 2;
				D.NetMen = In.Reach >= 2 ? 2 : 0;
				auto No = [&D](const char* Why) { D.bLaunch = false; D.Why = Why; return D; };
				if (In.Reach < 1) return No("reach");
				if (In.bStoryOwnsMoment) return No("story");
				if (In.bPartyOut) return No("party_out");
				if ((In.bAtLair || In.bResting) && !In.bDawnRaid) return No("sanctuary");
				const bool bDark = In.Hour < 5.0 || In.Hour >= 22.0;
				if (bDark && !In.bLanternSeason) return No("night");
				if (In.SinceEscapeS < FreeRoamEscapeGraceS) return No("escape_grace");
				if (In.SinceLastPartyS < FreeRoamBaseCooldownS * P.HuntCooldownMul) return No("cooldown");
				if (In.Heat < P.HuntHeatGate) return No("heat");
				if (In.FreshSpoorAgeH > FreeRoamSpoorMaxAgeH || In.FreshSpoorDistM > FreeRoamSpoorMaxDistM) return No("no_trail");
				D.bLaunch = true;
				D.Why = "launch";
				return D;
			}
		}
	}
}
