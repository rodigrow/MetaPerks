"""Relocate old UE jump addresses and latent callbacks when editing a graph."""
from blueprint import Flow, finish, body, native, static, op, exported

ENGINE = "/Script/Engine"
UMG = "/Script/UMG"
SELF = op("EX_Self")
NULL = op("EX_NoObject")
OPTIONS = ("EnableResupplier", "EnableVampire", "EnableBornReady")
SLOT = "DRGTeamPerks_HostOptions"


def properties(obj):
    return {p["Name"]: p for p in obj["Data"]}


def fields(obj):
    return {p["Name"]: p for p in obj["LoadedProperties"]}


def load_options(asset):
    load = native(asset, ENGINE, "GameplayStatics", ["LoadGameFromSlot"])
    return static(load["LoadGameFromSlot"], op("EX_StringConst", Value=SLOT), op("EX_IntConst", Value=0))


class MissionGraph(Flow):
    """Indices refer to the pinned v1.0 graph. Empty blocks fall through."""

    def __init__(self, asset):
        super().__init__(body(asset))
        self.asset = asset
        self.graph = asset["Exports"][0]
        self.initial = len(asset["Imports"])
        self.blocks = [[expr] for expr in self.original]
        self.names = []
        self.extra = []
        self.entry = exported(asset, "ReceiveBeginPlay")[1]["ScriptBytecode"][0]["Parameters"][0]
        self.link(self.entry, "Value", self.targets[self.entry["Value"]])

    def replace(self, index, *steps):
        self.blocks[index] = list(steps)

    def insert(self, index, *steps):
        self.blocks[index][0:0] = steps

    def compile(self):
        groups = []
        for index, steps in enumerate(self.blocks):
            expr = self.original[index]
            if any(step is expr for step in steps):
                self.preserve(expr)
                if expr.get("StackNode") == -20:
                    assert self.asset["Imports"][19]["ObjectName"] == "Delay"
                    resume = expr["Parameters"][2]["Value"][0]
                    self.link(resume, "Value", self.targets[resume["Value"]])
            groups.append((index, *steps))
        groups[-2:-2] = self.extra
        finish(self.asset, self.graph, self.assemble(groups), self.initial, self.names)
