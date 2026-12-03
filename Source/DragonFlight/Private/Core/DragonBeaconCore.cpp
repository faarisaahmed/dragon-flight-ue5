#include "Core/DragonBeaconCore.h"

#include <algorithm>
#include <cmath>

namespace DragonCore
{
	namespace Hunt
	{
		namespace Beacon
		{
			const char* StateName(State S)
			{
				switch (S)
				{
				case State::Cold: return "cold";
				case State::Noticing: return "noticing";
				case State::Catching: return "catching";
				case State::Lit: return "lit";
				case State::Doused: return "doused";
				default: return "?";
				}
			}

			void Relay::SetPosts(const std::vector<Post>& InPosts, uint32_t Seed)
			{
				Posts = InPosts;
				SeedV = Seed;
				Reset();
			}

			void Relay::Reset()
			{
				St.assign(Posts.size(), PostState());
				R = Rng(SeedV);
				DousingIdx = -1;
				DousingFrac = 0.0;
			}

			int Relay::Find(const std::string& Id) const
			{
				for (size_t i = 0; i < Posts.size(); ++i) if (Posts[i].Id == Id) return static_cast<int>(i);
				return -1;
			}

			void Relay::Enter(int I, State S, std::vector<Event>* Out, const std::string& Why)
			{
				PostState& P = St[static_cast<size_t>(I)];
				P.S = S;
				P.T = 0.0;
				P.DouseHeld = 0.0;
				if (!Out) return;
				Event E;
				E.PostIndex = I;
				E.Why = Why;
				switch (S)
				{
				case State::Noticing: E.What = Event::Kind::Noticed; break;
				case State::Catching: E.What = Event::Kind::Catching; break;
				case State::Lit: E.What = Event::Kind::Lit; break;
				case State::Doused: E.What = Event::Kind::Doused; break;
				default: return;
				}
				Out->push_back(E);
				if (S == State::Lit && Posts[static_cast<size_t>(I)].bEnd)
				{
					Event End = E;
					End.What = Event::Kind::ReachedEnd;
					Out->push_back(End);
				}
			}

			bool Relay::Ignite(int I, const std::string& Why)
			{
				if (I < 0 || I >= Num()) return false;
				const State S = St[static_cast<size_t>(I)].S;
				if (S != State::Cold && S != State::Noticing) return false;
				Pending.push_back({ I, Why });
				return true;
			}

			void Relay::SparkAt(const Vec3& P)
			{
				for (int i = 0; i < Num(); ++i)
					if (Dist(Posts[static_cast<size_t>(i)].Pos, P) < 6.0) Ignite(i, "spark");
			}

			void Relay::ColdAll()
			{
				for (PostState& P : St) P = PostState();
				Pending.clear();
				DousingIdx = -1;
				DousingFrac = 0.0;
			}

			void Relay::Force(int I, State S)
			{
				if (I < 0 || I >= Num()) return;
				Enter(I, S, nullptr, "force");
			}

			double Relay::NoticeDelay(int I, const Env& E, const Params& P)
			{
				double D = P.NoticeBaseS + P.NoticeRandS * R.U();
				if (E.bNight && !Posts[static_cast<size_t>(I)].bOwl) D *= P.NightMul;
				return D;
			}

			void Relay::Tick(double Dt, const Env& E, const Params& P, std::vector<Event>& Out)
			{
				if (!(Dt > 0.0) || !std::isfinite(Dt)) return;
				for (const auto& Pn : Pending)
					if (St[static_cast<size_t>(Pn.first)].S == State::Cold || St[static_cast<size_t>(Pn.first)].S == State::Noticing)
						Enter(Pn.first, State::Catching, &Out, Pn.second);
				Pending.clear();

				DousingIdx = -1;
				DousingFrac = 0.0;
				const double Vis = Clamp(E.Visibility01, 0.0, 1.0);
				for (int i = 0; i < Num(); ++i)
				{
					PostState& S = St[static_cast<size_t>(i)];
					const Post& Po = Posts[static_cast<size_t>(i)];
					S.T += Dt;
					// his spray over the pyre
					const bool bOver = Dist2D(E.Dragon, Po.Pos) < P.DouseR && E.DragonAglM < P.DouseAglMax && E.DragonSpeed < P.DouseSpeedMax
						&& E.DragonWet01 >= P.DouseWetMin;
					if (S.S != State::Doused && bOver)
					{
						S.DouseHeld += Dt;
						const double Need = S.S == State::Lit ? P.DouseLitS : P.DouseColdS;
						DousingIdx = i;
						DousingFrac = Clamp(S.DouseHeld / Need, 0.0, 1.0);
						if (S.DouseHeld >= Need) { Enter(i, State::Doused, &Out, "doused"); continue; }
					}
					else if (!bOver) S.DouseHeld = std::max(0.0, S.DouseHeld - Dt * 0.5);

					switch (S.S)
					{
					case State::Noticing:
						if (S.T >= S.NoticeAt)
						{
							// does he see it? (overcast 0.5, fog 0.2): if not, he looks again later
							if (R.U() <= Vis) Enter(i, State::Catching, &Out, "relay");
							else { S.T = 0.0; S.NoticeAt = P.RetryS + P.NoticeRandS * R.U(); }
						}
						break;
					case State::Catching:
						if (S.T >= P.CatchS)
						{
							if (R.U() <= 1.0 - 0.5 * Clamp(E.Rain01, 0.0, 1.0))
							{
								Enter(i, State::Lit, &Out, "ablaze");
								for (int N : Po.Next)
								{
									PostState& NS = St[static_cast<size_t>(N)];
									if (NS.S != State::Cold) continue;
									Enter(N, State::Noticing, &Out, Po.Id);
									NS.NoticeAt = NoticeDelay(N, E, P);
									NS.From = i;
								}
							}
							else S.T = std::max(0.0, P.CatchS - P.RetryS);   // the tinder went out in the rain: again
						}
						break;
					default: break;
					}
				}
			}

			int Relay::CountIn(State S) const
			{
				int N = 0;
				for (const PostState& P : St) N += P.S == S ? 1 : 0;
				return N;
			}

			bool Relay::EndLit() const
			{
				for (int i = 0; i < Num(); ++i) if (Posts[static_cast<size_t>(i)].bEnd && St[static_cast<size_t>(i)].S == State::Lit) return true;
				return false;
			}
		}
	}
}
