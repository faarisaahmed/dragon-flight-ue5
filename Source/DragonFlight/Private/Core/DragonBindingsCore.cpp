#include "Core/DragonBindingsCore.h"
#include "DragonCompiler.h"
#include "Core/DragonJson.h"

#include <algorithm>
#include <cstddef>
#include <string>
#include <vector>

namespace DragonCore
{
	namespace Bindings
	{
		namespace
		{
			// The Controls page sections. A typo in a group would silently create a page section
			// with no header, so the parser knows the list.
			const char* const KnownGroups[] = { "flight", "camera", "verbs", "global", "menu", "dev" };

			bool IsKnownGroup(const std::string& Group)
			{
				for (const char* G : KnownGroups)
				{
					if (Group == G) return true;
				}
				return false;
			}

			bool StartsWith(const std::string& S, const char* Prefix)
			{
				const size_t N = std::char_traits<char>::length(Prefix);
				return S.size() >= N && S.compare(0, N, Prefix) == 0;
			}

			bool Contains(const std::vector<std::string>& List, const std::string& Value)
			{
				return std::find(List.begin(), List.end(), Value) != List.end();
			}

			std::string Path(const char* Base, size_t Index, const char* Member = nullptr)
			{
				std::string Out = Base;
				Out += "[" + std::to_string(Index) + "]";
				if (Member)
				{
					Out += ".";
					Out += Member;
				}
				return Out;
			}

			bool Fail(std::string* OutError, const std::string& Message)
			{
				if (OutError) *OutError = Message;
				return false;
			}

			/** A strict array of non-empty strings. */
			bool ReadStringList(const Json& V, const std::string& Where, std::vector<std::string>& Out, std::string* OutError)
			{
				Out.clear();
				if (!V.IsArray()) return Fail(OutError, Where + ": must be an array of strings");
				for (size_t i = 0; i < V.Size(); ++i)
				{
					const Json& Item = V.At(i);
					if (!Item.IsString() || Item.AsString().empty()) return Fail(OutError, Where + "[" + std::to_string(i) + "]: must be a non-empty string");
					Out.push_back(Item.AsString());
				}
				return true;
			}

			/** The lenient twin for the user file: bad items are dropped with a warning. */
			void ReadStringListLenient(const Json& V, const std::string& Where, std::vector<std::string>& Out, std::vector<std::string>* OutWarnings)
			{
				Out.clear();
				if (!V.IsArray())
				{
					if (OutWarnings) OutWarnings->push_back(Where + ": not an array (ignored)");
					return;
				}
				for (size_t i = 0; i < V.Size(); ++i)
				{
					const Json& Item = V.At(i);
					if (!Item.IsString() || Item.AsString().empty())
					{
						if (OutWarnings) OutWarnings->push_back(Where + "[" + std::to_string(i) + "]: not a key name (skipped)");
						continue;
					}
					Out.push_back(Item.AsString());
				}
			}

			bool HasKey(const ActionDef& A, const std::string& Key)
			{
				return Contains(A.Kbm, Key) || Contains(A.Pad, Key);
			}

			/** Deliberate overlaps count from either side: Land lists Interact, so Interact may share with Land too. */
			bool MayShare(const ActionDef& A, const ActionDef& B)
			{
				return Contains(A.Shares, B.Id) || Contains(B.Shares, A.Id);
			}

			/** The keys of List that belong on that list (keyboard/mouse or pad), duplicates dropped, order kept. */
			std::vector<std::string> CleanList(const std::vector<std::string>& List, bool bPadList, const std::string& Where, std::vector<std::string>* OutWarnings)
			{
				std::vector<std::string> Out;
				for (const std::string& Key : List)
				{
					const Device D = DeviceOf(Key);
					const bool bRightList = bPadList ? D == Device::Pad : (D == Device::Keyboard || D == Device::Mouse);
					if (!bRightList)
					{
						if (OutWarnings) OutWarnings->push_back(Where + ": '" + Key + "' is not a " + (bPadList ? "pad" : "keyboard or mouse") + " key (dropped)");
						continue;
					}
					if (Contains(Out, Key))
					{
						if (OutWarnings) OutWarnings->push_back(Where + ": '" + Key + "' listed twice (dropped)");
						continue;
					}
					Out.push_back(Key);
				}
				return Out;
			}
		}

		uint32_t ContextFromName(const std::string& Name)
		{
			if (Name == "air") return CtxAir;
			if (Name == "ground") return CtxGround;
			if (Name == "menu") return CtxMenu;
			if (Name == "global") return CtxGlobal;
			if (Name == "dev") return CtxDev;
			return 0;
		}

		bool ContextsOverlap(uint32_t A, uint32_t B)
		{
			// Global and dev keys are read while playing, in the air and on the ground alike, so they
			// collide with any flight or ground action (and with each other). They are read over the
			// menus too (SDragonUIRoot::OnPreviewKeyDown handles Pause, Chart, the controls reference,
			// Sky & Time, the HUD cycle, the report and dev keys before any screen sees the key), so a
			// menu key bound to one would never reach its screen: they collide with menu actions too.
			const auto Expand = [](uint32_t C)
			{
				if (C & (CtxGlobal | CtxDev)) C |= CtxAir | CtxGround | CtxMenu;
				return C & (CtxAir | CtxGround | CtxMenu);
			};
			return (Expand(A) & Expand(B)) != 0;
		}

		std::string AxisTwinOf(const std::string& Key)
		{
			if (Key == "Gamepad_LeftTrigger") return "Gamepad_LeftTriggerAxis";
			if (Key == "Gamepad_RightTrigger") return "Gamepad_RightTriggerAxis";
			const auto Stick = [&Key](const char* Prefix, const char* X, const char* Y) -> std::string
			{
				if (!StartsWith(Key, Prefix)) return std::string();
				const std::string Dir = Key.substr(std::string(Prefix).size());
				if (Dir == "Up" || Dir == "Down") return Y;
				if (Dir == "Left" || Dir == "Right") return X;
				return std::string();
			};
			std::string Twin = Stick("Gamepad_LeftStick_", "Gamepad_LeftX", "Gamepad_LeftY");
			if (Twin.empty()) Twin = Stick("Gamepad_RightStick_", "Gamepad_RightX", "Gamepad_RightY");
			return Twin;
		}

		Device DeviceOf(const std::string& KeyName)
		{
			if (KeyName.empty()) return Device::Unknown;
			if (StartsWith(KeyName, "Gamepad_")) return Device::Pad;
			// The mouse buttons by name, plus everything "Mouse*" (scroll up/down, the wheel and
			// movement axes): none of the keyboard's FKey names starts with "Mouse".
			if (KeyName == "LeftMouseButton" || KeyName == "RightMouseButton" || KeyName == "MiddleMouseButton") return Device::Mouse;
			if (StartsWith(KeyName, "ThumbMouseButton") || StartsWith(KeyName, "Mouse")) return Device::Mouse;
			return Device::Keyboard;
		}

		int Table::Find(const std::string& Id) const
		{
			for (size_t i = 0; i < Actions.size(); ++i)
			{
				if (Actions[i].Id == Id) return static_cast<int>(i);
			}
			return -1;
		}

		int Table::FindAxis(const std::string& Id) const
		{
			for (size_t i = 0; i < Axes.size(); ++i)
			{
				if (Axes[i].Id == Id) return static_cast<int>(i);
			}
			return -1;
		}

		bool ParseDefaults(const std::string& JsonText, Table& Out, std::string* OutError)
		{
			Out = Table();
			Json Root;
			std::string ParseError;
			if (!Json::Parse(JsonText, Root, &ParseError)) return Fail(OutError, "bindings.json: " + ParseError);
			if (!Root.IsObject()) return Fail(OutError, "bindings.json: the top level must be an object");

			for (size_t i = 0; i < Root.Size(); ++i)
			{
				const std::string& Key = Root.KeyAt(i);
				if (Key != "format" && Key != "_note" && Key != "actions" && Key != "axes") return Fail(OutError, "bindings.json: unknown member '" + Key + "'");
			}
			const Json& Format = Root["format"];
			if (!Format.IsNumber() || Format.AsInt() != 1) return Fail(OutError, "format: must be 1");
			Out.Format = 1;

			const Json& Actions = Root["actions"];
			if (!Actions.IsArray()) return Fail(OutError, "actions: must be an array");
			for (size_t i = 0; i < Actions.Size(); ++i)
			{
				const Json& A = Actions.At(i);
				if (!A.IsObject()) return Fail(OutError, Path("actions", i) + ": must be an object");
				for (size_t m = 0; m < A.Size(); ++m)
				{
					const std::string& Member = A.KeyAt(m);
					static const char* const Allowed[] = { "id", "label", "group", "contexts", "kbm", "pad", "rebind", "protected", "hold", "shares", "_note" };
					bool bKnown = false;
					for (const char* Name : Allowed)
					{
						if (Member == Name) bKnown = true;
					}
					if (!bKnown) return Fail(OutError, Path("actions", i) + ": unknown member '" + Member + "'");
				}

				ActionDef Def;
				const Json& Id = A["id"];
				if (!Id.IsString() || Id.AsString().empty()) return Fail(OutError, Path("actions", i, "id") + ": must be a non-empty string");
				Def.Id = Id.AsString();
				if (Out.Find(Def.Id) >= 0) return Fail(OutError, Path("actions", i, "id") + ": '" + Def.Id + "' appears twice");

				const Json& Label = A["label"];
				if (!Label.IsString() || Label.AsString().empty()) return Fail(OutError, Path("actions", i, "label") + ": must be a non-empty string");
				Def.Label = Label.AsString();

				const Json& Group = A["group"];
				if (!Group.IsString()) return Fail(OutError, Path("actions", i, "group") + ": must be a string");
				if (!IsKnownGroup(Group.AsString())) return Fail(OutError, Path("actions", i, "group") + ": unknown '" + Group.AsString() + "'");
				Def.Group = Group.AsString();

				std::vector<std::string> Contexts;
				if (!ReadStringList(A["contexts"], Path("actions", i, "contexts"), Contexts, OutError)) return false;
				if (Contexts.empty()) return Fail(OutError, Path("actions", i, "contexts") + ": needs at least one context");
				for (const std::string& C : Contexts)
				{
					const uint32_t Bit = ContextFromName(C);
					if (Bit == 0) return Fail(OutError, Path("actions", i, "contexts") + ": unknown '" + C + "'");
					Def.Contexts |= Bit;
				}

				if (A.Has("kbm") && !ReadStringList(A["kbm"], Path("actions", i, "kbm"), Def.Kbm, OutError)) return false;
				if (A.Has("pad") && !ReadStringList(A["pad"], Path("actions", i, "pad"), Def.Pad, OutError)) return false;
				if (A.Has("shares") && !ReadStringList(A["shares"], Path("actions", i, "shares"), Def.Shares, OutError)) return false;

				const auto ReadFlag = [&](const char* Name, bool& Flag)
				{
					if (!A.Has(Name)) return true;
					const Json& V = A[Name];
					if (!V.IsBool()) return Fail(OutError, Path("actions", i, Name) + ": must be true or false");
					Flag = V.AsBool();
					return true;
				};
				if (!ReadFlag("rebind", Def.bRebindable) || !ReadFlag("protected", Def.bProtected) || !ReadFlag("hold", Def.bHold)) return false;

				Out.Actions.push_back(Def);
			}

			if (Root.Has("axes"))
			{
				const Json& Axes = Root["axes"];
				if (!Axes.IsArray()) return Fail(OutError, "axes: must be an array");
				for (size_t i = 0; i < Axes.Size(); ++i)
				{
					const Json& X = Axes.At(i);
					if (!X.IsObject()) return Fail(OutError, Path("axes", i) + ": must be an object");
					for (size_t m = 0; m < X.Size(); ++m)
					{
						const std::string& Member = X.KeyAt(m);
						if (Member != "id" && Member != "key" && Member != "_note") return Fail(OutError, Path("axes", i) + ": unknown member '" + Member + "'");
					}
					AxisDef Def;
					if (!X["id"].IsString() || X["id"].AsString().empty()) return Fail(OutError, Path("axes", i, "id") + ": must be a non-empty string");
					if (!X["key"].IsString() || X["key"].AsString().empty()) return Fail(OutError, Path("axes", i, "key") + ": must be a non-empty string");
					Def.Id = X["id"].AsString();
					Def.Key = X["key"].AsString();
					if (Out.FindAxis(Def.Id) >= 0) return Fail(OutError, Path("axes", i, "id") + ": '" + Def.Id + "' appears twice");
					Out.Axes.push_back(Def);
				}
			}
			return true;
		}

		bool ParseUser(const std::string& JsonText, UserFile& Out, std::vector<std::string>* OutWarnings)
		{
			Out = UserFile();
			Json Root;
			std::string ParseError;
			if (!Json::Parse(JsonText, Root, &ParseError))
			{
				if (OutWarnings) OutWarnings->push_back("bindings.user.json: " + ParseError);
				return false;
			}
			if (!Root.IsObject())
			{
				if (OutWarnings) OutWarnings->push_back("bindings.user.json: the top level is not an object (ignored)");
				return true;
			}
			for (size_t i = 0; i < Root.Size(); ++i)
			{
				const std::string& Key = Root.KeyAt(i);
				if (Key != "format" && Key != "overrides" && Key != "_note" && OutWarnings) OutWarnings->push_back("bindings.user.json: unknown member '" + Key + "' (ignored)");
			}
			// A newer format is still read as far as it is understood: losing the player's keys
			// over a version number would be worse than a skipped field.
			if (Root.Has("format") && Root["format"].AsInt(0) != 1 && OutWarnings) OutWarnings->push_back("bindings.user.json: format " + std::to_string(Root["format"].AsInt(0)) + " (reading it as 1)");

			const Json& Overrides = Root["overrides"];
			if (Overrides.IsNull()) return true;
			if (!Overrides.IsObject())
			{
				if (OutWarnings) OutWarnings->push_back("overrides: not an object (ignored)");
				return true;
			}
			for (size_t i = 0; i < Overrides.Size(); ++i)
			{
				const std::string& Id = Overrides.KeyAt(i);
				const Json& Entry = Overrides.ValueAt(i);
				const std::string Where = "overrides." + Id;
				if (Id.empty() || !Entry.IsObject())
				{
					if (OutWarnings) OutWarnings->push_back(Where + ": not an object (skipped)");
					continue;
				}
				bool bDuplicate = false;
				for (const Override& Prev : Out.Overrides)
				{
					if (Prev.Id == Id) bDuplicate = true;
				}
				if (bDuplicate)
				{
					if (OutWarnings) OutWarnings->push_back(Where + ": appears twice (the first wins)");
					continue;
				}
				Override O;
				O.Id = Id;
				for (size_t m = 0; m < Entry.Size(); ++m)
				{
					const std::string& Member = Entry.KeyAt(m);
					if (Member == "kbm")
					{
						O.bHasKbm = Entry.ValueAt(m).IsArray();
						ReadStringListLenient(Entry.ValueAt(m), Where + ".kbm", O.Kbm, OutWarnings);
					}
					else if (Member == "pad")
					{
						O.bHasPad = Entry.ValueAt(m).IsArray();
						ReadStringListLenient(Entry.ValueAt(m), Where + ".pad", O.Pad, OutWarnings);
					}
					else if (OutWarnings)
					{
						OutWarnings->push_back(Where + ": unknown member '" + Member + "' (ignored)");
					}
				}
				if (!O.bHasKbm && !O.bHasPad)
				{
					if (OutWarnings) OutWarnings->push_back(Where + ": no kbm or pad list (skipped)");
					continue;
				}
				Out.Overrides.push_back(O);
			}
			return true;
		}

		std::string WriteUser(const UserFile& In)
		{
			std::vector<const Override*> Sorted;
			for (const Override& O : In.Overrides)
			{
				if (!O.Id.empty() && (O.bHasKbm || O.bHasPad)) Sorted.push_back(&O);
			}
			std::stable_sort(Sorted.begin(), Sorted.end(), [](const Override* A, const Override* B) { return A->Id < B->Id; });

			const auto ToArray = [](const std::vector<std::string>& List)
			{
				Json A = Json::MakeArray();
				for (const std::string& K : List) A.Push(Json(K));
				return A;
			};
			Json Overrides = Json::MakeObject();
			for (const Override* O : Sorted)
			{
				Json Entry = Json::MakeObject();
				if (O->bHasKbm) Entry.Set("kbm", ToArray(O->Kbm));
				if (O->bHasPad) Entry.Set("pad", ToArray(O->Pad));
				Overrides.Set(O->Id, Entry);
			}
			Json Root = Json::MakeObject();
			Root.Set("format", Json(1));
			Root.Set("overrides", Overrides);
			return Root.Dump(2) + "\n";
		}

		void ApplyOverrides(const Table& Defaults, const UserFile& User, Table& Out, std::vector<std::string>* OutWarnings)
		{
			Out = Defaults;
			for (const Override& O : User.Overrides)
			{
				const int Index = Out.Find(O.Id);
				if (Index < 0)
				{
					if (OutWarnings) OutWarnings->push_back("override for unknown action '" + O.Id + "' (ignored)");
					continue;
				}
				ActionDef& A = Out.Actions[static_cast<size_t>(Index)];
				if (!A.bRebindable)
				{
					if (OutWarnings) OutWarnings->push_back("override for '" + O.Id + "', which cannot be rebound (ignored)");
					continue;
				}
				const ActionDef& D = Defaults.Actions[static_cast<size_t>(Index)];
				if (O.bHasKbm)
				{
					std::vector<std::string> Kbm = CleanList(O.Kbm, false, O.Id + ".kbm", OutWarnings);
					// Pause, Chart and the menu keys must stay reachable: a protected action never
					// loses the last key of a device it had by default.
					if (A.bProtected && Kbm.empty() && !D.Kbm.empty())
					{
						if (OutWarnings) OutWarnings->push_back("'" + O.Id + "' is protected: keeps its default keyboard keys");
						Kbm = D.Kbm;
					}
					A.Kbm = Kbm;
				}
				if (O.bHasPad)
				{
					std::vector<std::string> Pad = CleanList(O.Pad, true, O.Id + ".pad", OutWarnings);
					if (A.bProtected && Pad.empty() && !D.Pad.empty())
					{
						if (OutWarnings) OutWarnings->push_back("'" + O.Id + "' is protected: keeps its default pad buttons");
						Pad = D.Pad;
					}
					A.Pad = Pad;
				}
			}
		}

		UserFile Diff(const Table& Defaults, const Table& Current)
		{
			UserFile Out;
			for (const ActionDef& C : Current.Actions)
			{
				const int Index = Defaults.Find(C.Id);
				if (Index < 0) continue;
				const ActionDef& D = Defaults.Actions[static_cast<size_t>(Index)];
				Override O;
				O.Id = C.Id;
				O.bHasKbm = C.Kbm != D.Kbm;
				O.bHasPad = C.Pad != D.Pad;
				if (!O.bHasKbm && !O.bHasPad) continue;
				if (O.bHasKbm) O.Kbm = C.Kbm;
				if (O.bHasPad) O.Pad = C.Pad;
				Out.Overrides.push_back(O);
			}
			return Out;
		}

		std::vector<Conflict> FindConflicts(const Table& T)
		{
			std::vector<Conflict> Out;
			for (size_t a = 0; a < T.Actions.size(); ++a)
			{
				const ActionDef& A = T.Actions[a];
				for (size_t b = a + 1; b < T.Actions.size(); ++b)
				{
					const ActionDef& B = T.Actions[b];
					if (!ContextsOverlap(A.Contexts, B.Contexts) || MayShare(A, B)) continue;
					const auto Check = [&](const std::vector<std::string>& Keys)
					{
						for (const std::string& K : Keys)
						{
							if (!HasKey(B, K)) continue;
							Conflict C;
							C.A = static_cast<int>(a);
							C.B = static_cast<int>(b);
							C.Key = K;
							Out.push_back(C);
						}
					};
					Check(A.Kbm);
					Check(A.Pad);
				}
			}
			return Out;
		}

		int ConflictFor(const Table& T, int Action, const std::string& Key)
		{
			if (Action < 0 || static_cast<size_t>(Action) >= T.Actions.size() || Key.empty()) return -1;
			const ActionDef& Me = T.Actions[static_cast<size_t>(Action)];
			for (size_t i = 0; i < T.Actions.size(); ++i)
			{
				if (static_cast<int>(i) == Action) continue;
				const ActionDef& Other = T.Actions[i];
				if (!HasKey(Other, Key)) continue;
				if (!ContextsOverlap(Me.Contexts, Other.Contexts) || MayShare(Me, Other)) continue;
				return static_cast<int>(i);
			}
			return -1;
		}

		int AxisConflictFor(const Table& T, const Table& Defaults, int Action, const std::string& Key)
		{
			if (Action < 0 || static_cast<size_t>(Action) >= T.Actions.size()) return -1;
			const std::string Twin = AxisTwinOf(Key);
			if (Twin.empty()) return -1;
			// Only flight reads the axes: a menu-only action may use the trigger (MenuSubPrev on L2).
			if (!ContextsOverlap(T.Actions[static_cast<size_t>(Action)].Contexts, CtxAir | CtxGround)) return -1;
			// What the game ships with is deliberate (Fire on R2 beside the climb axis).
			const int D = Defaults.Find(T.Actions[static_cast<size_t>(Action)].Id);
			if (D >= 0 && HasKey(Defaults.Actions[static_cast<size_t>(D)], Key)) return -1;
			for (size_t i = 0; i < T.Axes.size(); ++i)
			{
				if (T.Axes[i].Key == Twin) return static_cast<int>(i);
			}
			return -1;
		}

		std::vector<std::string> Validate(const Table& T)
		{
			std::vector<std::string> Out;
			for (const ActionDef& A : T.Actions)
			{
				if (A.Contexts == 0) Out.push_back(A.Id + ": no context");
				const auto CheckList = [&](const std::vector<std::string>& List, bool bPadList)
				{
					const char* ListName = bPadList ? "pad" : "kbm";
					for (size_t i = 0; i < List.size(); ++i)
					{
						const std::string& K = List[i];
						const Device D = DeviceOf(K);
						if (D == Device::Unknown) Out.push_back(A.Id + ": " + ListName + " has an empty key name");
						else if (bPadList && D != Device::Pad) Out.push_back(A.Id + ": '" + K + "' is not a pad key but is in \"pad\"");
						else if (!bPadList && D == Device::Pad) Out.push_back(A.Id + ": '" + K + "' is a pad key but is in \"kbm\"");
						for (size_t j = 0; j < i; ++j)
						{
							if (List[j] == K) Out.push_back(A.Id + ": " + ListName + " has '" + K + "' twice");
						}
					}
				};
				CheckList(A.Kbm, false);
				CheckList(A.Pad, true);
				if (A.bProtected && A.Kbm.empty() && A.Pad.empty()) Out.push_back(A.Id + ": protected but bound to nothing");
				for (const std::string& S : A.Shares)
				{
					if (S == A.Id) Out.push_back(A.Id + ": shares with itself");
					else if (T.Find(S) < 0) Out.push_back(A.Id + ": shares names unknown action '" + S + "'");
				}
			}
			for (const AxisDef& X : T.Axes)
			{
				if (DeviceOf(X.Key) != Device::Pad) Out.push_back("axis " + X.Id + ": '" + X.Key + "' is not a pad axis");
			}
			return Out;
		}
	}
}
