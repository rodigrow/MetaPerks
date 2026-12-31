"""Regression checks on generated Blueprint instructions, independent of the game."""
import unittest
from itertools import product

from blueprint import Flow, body, exported, offsets, size, token
from build import generate
from graphs import fields, properties, OPTIONS


def nodes(tree):
    if isinstance(tree, list):
        for child in tree:
            yield from nodes(child)
    elif isinstance(tree, dict):
        yield tree
        for child in tree.values():
            yield from nodes(child)


def function(asset, node):
    if "VirtualFunctionName" in node:
        return node["VirtualFunctionName"]
    ref = node.get("StackNode", 0)
    if ref:
        return (asset["Exports"][ref-1] if ref > 0 else asset["Imports"][-ref-1])["ObjectName"]


class GraphTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets = generate()
        cls.guest = cls.assets["BP_MetaPerksGuest"]

    def test_vm_offsets_and_latent_callbacks(self):
        for asset in self.assets.values():
            graph = Flow(body(asset)) if body(asset) else None
            for exp in asset["Exports"]:
                code = exp.get("ScriptBytecode")
                if not code:
                    continue
                self.assertEqual(offsets(code)[1], exp["ScriptBytecodeSize"])
                targets = Flow(code).targets
                for node in nodes(code):
                    for key in ("CodeOffset", "PushingAddress"):
                        if key in node:
                            self.assertIn(node[key], targets)
                    if "ContextExpression" in node:
                        self.assertEqual(node["Offset"], size(node["ContextExpression"]))
                    name = function(asset, node)
                    self.assertNotEqual(name, "PostGameMessage")
                    if name == "Delay":
                        latent = node["Parameters"][2]["Value"]
                        self.assertIn(latent[0]["Value"], targets)
                        self.assertEqual(latent[2]["Value"], exp["ObjectName"])
                    if name and name.startswith("ExecuteUbergraph_"):
                        self.assertIn(node["Parameters"][0]["Value"], graph.targets)

    def test_guest_initialization(self):
        # Evaluate the emitted guest branches from local possession to HUD setup.
        # Mock only game state. Conditions outside this subset must fail loudly.
        asset = self.guest
        code = body(asset)
        targets = Flow(code).targets
        start = next(i for i, step in enumerate(code) if function(asset, step) == "ServerSubmitRanks")
        for dash, iron, spent, charges in product((False, True), repeat=4):
            def condition(node):
                if "ContextExpression" in node:
                    return condition(node["ContextExpression"])
                name = function(asset, node)
                params = node.get("Parameters", [])
                if name == "IsValid":
                    return params[0].get("Variable", {}).get("New", {}).get("Path") != ["PerkStatusWidget"]
                if name == "Array_Contains":
                    return {-37: dash, -53: iron}[params[1]["Value"]]
                if name == "EqualEqual_IntInt":
                    self.assertIn("LastStage", str(params[0]))
                    return False
                if name == "Greater_FloatFloat":
                    return False
                if name == "Greater_IntInt":
                    inner = params[0].get("ContextExpression", params[0])
                    return {"And_IntInt": False, "GetChargesUsed": spent,
                            "GetRemainingUseCharges": charges}[function(asset, inner)]
                raise AssertionError(name)

            pc, writes = start, set()
            for _ in range(100):
                node = code[pc]
                if any(function(asset, item) == "Create" for item in nodes(node)):
                    break
                if token(node) == "EX_Jump" or (token(node) == "EX_JumpIfNot" and
                                                not condition(node["BooleanExpression"])):
                    pc = targets[node["CodeOffset"]]
                    continue
                for part in nodes(node.get("VariableExpression")):
                    if "New" in part:
                        writes.update(part["New"]["Path"])
                pc += 1
            else:
                self.fail("Guest never reached the HUD")
            self.assertEqual("CanDash" in writes, not dash)
            self.assertEqual("IronWillStatusEffect" in writes, not (iron or spent))

    def test_rpc_and_replication(self):
        asset = self.guest
        rpc = exported(asset, "ServerSubmitRanks")[1]
        self.assertIn("FUNC_NetServer", rpc["FunctionFlags"])
        self.assertIn("FUNC_NetReliable", rpc["FunctionFlags"])
        self.assertIn("RanksReceived", str(rpc["ScriptBytecode"][0]))
        self.assertEqual(token(rpc["ScriptBytecode"][1]), "EX_Return")
        limits = [[n["Value"] for n in p["Parameters"][1:]]
                  for p in nodes(rpc["ScriptBytecode"]) if function(asset, p) == "Clamp"]
        self.assertEqual(limits, [[0, 3]] * 4)
        props = fields(asset["Exports"][2])
        for name in ("TargetPlayer", "TeamPassiveMask", "ServerPerksReady"):
            self.assertEqual(props[name]["BlueprintReplicationCondition"], "COND_None")
            self.assertIn("CPF_Net", props[name]["PropertyFlags"])
        self.assertTrue(properties(asset["Exports"][3])["bOnlyRelevantToOwner"]["Value"])

    def test_status_cleanup_and_settings(self):
        for name in ("InitCave", "BP_MetaPerksGuest"):
            asset = self.assets[name]
            end = exported(asset, "ReceiveEndPlay")[1]
            self.assertIn("RemoveFromParent", [function(asset, n) for n in nodes(end["ScriptBytecode"])])
            calls = [function(asset, n) for n in nodes(body(asset))]
            for fn in ("SetAnchorsInViewport", "SetRenderScale", "SetRenderTransformAngle"):
                self.assertEqual(calls.count(fn), 1)
            self.assertNotIn("SetCharacterEquippedPerks", calls)
        page = self.assets["WBP_PerkOptions"]
        controls = fields(page["Exports"][5])
        for name in ("TopLeft", "CustomPosition", "HudX", "HudY", "HudSize", "HudAngle", "MissionDiagnostics"):
            self.assertIn(name, controls)
        for name in OPTIONS:
            self.assertIn(name, str(body(self.assets["InitSpacerig"])))

    def test_menu_does_not_edit_saved_loadouts(self):
        asset = self.assets["InitSpacerig"]
        calls = [function(asset, n) for n in nodes(body(asset))]
        self.assertIn("SetIsEnabled", calls)
        self.assertIn("GetParent", calls)
        self.assertNotIn("SaveGameToSlot", calls)
        self.assertIn("Array_Clear", calls)
        self.assertNotIn("EquippedPerks", str(body(asset)))
