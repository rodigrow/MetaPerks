"""Use the game's selected-item presentation without changing loadouts."""
from copy import deepcopy

from blueprint import (Flow, add_import, body, exported, finish, integer, local, local_value,
                       member, method, native, obj, op, path_class, put, put_bool,
                       put_object, real, ret, static)
from graphs import ENGINE, UMG, SELF, NULL, OPTIONS, fields, load_options


def begin_play(asset, mission, flow):
    # Give this actor its own timer even if Mod Hub isn't installed.
    cls = asset["Exports"][8]
    event = deepcopy(exported(mission, "ReceiveBeginPlay")[1])
    parent = native(asset, ENGINE, "Actor", ["ReceiveBeginPlay"])["ReceiveBeginPlay"]
    event.update(OuterIndex=9, ClassIndex=-6, TemplateIndex=-13, SuperIndex=parent, SuperStruct=parent,
                 SerializationBeforeSerializationDependencies=[parent],
                 CreateBeforeSerializationDependencies=[1, -8], CreateBeforeCreateDependencies=[9, parent])
    flow.link(event["ScriptBytecode"][0]["Parameters"][0], "Value", "sleep")
    asset["Exports"].append(event)
    asset["DependsMap"].append([])
    index = len(asset["Exports"])
    cls["FuncMap"].append(["ReceiveBeginPlay", index])
    cls["Children"].insert(0, index)
    cls["CreateBeforeSerializationDependencies"].append(index)


def configure(asset, mission, version):
    initial = len(asset["Imports"])
    graph = asset["Exports"][0]
    info = exported(asset, "GetModInfo")[1]
    info["ScriptBytecode"][2]["Expression"]["Value"]["LocalizedSource"]["Value"] = "v" + version
    finish(asset, info, info["ScriptBytecode"], initial)
    pages = exported(asset, "GetModPages")[1]
    finish(asset, pages, pages["ScriptBytecode"][1:], initial)

    old = body(asset)
    flow = Flow(old)
    begin_play(asset, mission, flow)
    system = native(asset, ENGINE, "KismetSystemLibrary", ["IsValid", "Delay"])
    math = native(asset, ENGINE, "KismetMathLibrary", ["EqualEqual_ObjectObject", "Less_IntInt", "Add_IntInt"])
    array = native(asset, ENGINE, "KismetArrayLibrary", ["Array_Length", "Array_Get", "Array_Clear"])
    find = native(asset, UMG, "WidgetBlueprintLibrary", ["GetAllWidgetsOfClass"])["GetAllWidgetsOfClass"]
    widget = native(asset, UMG, "Widget", ["SetIsEnabled", "GetIsEnabled", "GetParent"])
    grid = add_import(asset, "UniformGridPanel", "Class", -30)
    ui = add_import(asset, "UserWidget", "Class", -30)
    item_name = "ITM_LoadOut_PerksEquip_Item"
    cls = path_class(asset, "/Game/UI/Menu_Loadout/Perks/" + item_name, item_name + "_C",
                     "WidgetBlueprintGeneratedClass", UMG)
    save = path_class(asset, "/Game/DRGDashTrace/BP_TeamPerkSettings", "BP_TeamPerkSettings_C")
    refs = [obj(path_class(asset, "/Game/GameElements/KPI/Perks/PERK_" + name,
                           "PERK_" + name, "FloatPerkAsset", "/Script/FSD"))
            for name in ("Dash", "IronWill", "Resupplier", "Vampire", "BornReady")]

    template = fields(mission["Exports"][0])
    widgets = local_value(graph, "MenuItems", template["MissionPerkWidgets"])
    fields(graph)["MenuItems"]["Inner"].update(Name="MenuItems", PropertyClass=ui)
    index = local_value(graph, "MenuIndex", template["EntryPoint"])
    loaded = local_value(graph, "MenuRead", template["PerkStatusAdded"])
    options = local(graph, 1, "MenuOptions", save)
    item = local(graph, 1, "MenuItem", ui)
    tile = op("EX_DynamicCast", ClassPtr=cls, Target=item)
    parent = op("EX_DynamicCast", ClassPtr=grid, Target=method(item, widget["GetParent"]))

    def valid(x):
        return static(system["IsValid"], x)

    def matches(ref):
        return static(math["EqualEqual_ObjectObject"], member(tile, cls, "PerkAsset"), ref)

    timer = deepcopy(body(mission)[2])
    timer["StackNode"] = system["Delay"]
    timer["Parameters"][1] = real(0.65)
    latent = timer["Parameters"][2]
    latent["Struct"] = add_import(asset, "LatentActionInfo", "ScriptStruct", -21)
    latent["Value"][1]["Value"] = 88424001
    latent["Value"][2]["Value"] = graph["ObjectName"]
    flow.link(latent["Value"][0], "Value", "scan")
    length = static(array["Array_Length"], widgets)
    state = add_import(asset, "FSDGameState", "Class", add_import(asset, "/Script/FSD", "Package"))
    get_state = native(asset, ENGINE, "GameplayStatics", ["GetGameState"])["GetGameState"]
    rig = member(op("EX_DynamicCast", ClassPtr=state, Target=static(get_state, SELF)), state, "IsOnSpaceRig")
    groups = [
        ("events", *old[:-1]),  # preserve entry points used by the Mod Hub interface
        ("sleep", timer, ret()),
        ("scan", flow.branch(rig, "sleep"), static(find, SELF, widgets, obj(cls), op("EX_False")),
         flow.branch(static(math["Less_IntInt"], integer(0), length), "closed"),
         put(index, integer(0))),
        ("loop", flow.branch(static(math["Less_IntInt"], index, length), "clear"),
         static(array["Array_Get"], widgets, index, item),
         flow.branch(valid(tile), "next"), flow.branch(valid(parent), "next"),
         flow.branch(method(item, widget["GetIsEnabled"]), "next"),
         flow.branch(matches(refs[0]), "iron"), flow.jump("gray")),
        ("iron", flow.branch(matches(refs[1]), "passive"), flow.jump("gray")),
        ("passive", flow.branch(loaded, "load"), flow.jump("check")),
        ("load", put_object(options, op("EX_DynamicCast", ClassPtr=save, Target=load_options(asset))),
         put_bool(loaded, op("EX_True"))),
        ("check", flow.branch(valid(options), "next")),
    ]
    for i, name in enumerate(OPTIONS):
        groups.append((name, flow.branch(matches(refs[i+2]), OPTIONS[i+1] if i < 2 else "next"),
                       flow.branch(member(options, save, name), "next"), flow.jump("gray")))
    groups.extend([
        ("gray", method(item, widget["SetIsEnabled"], op("EX_False"))),
        ("next", put(index, static(math["Add_IntInt"], index, integer(1))), flow.jump("loop")),
        ("closed", put_object(options, NULL), put_bool(loaded, op("EX_False"))),
        ("clear", static(array["Array_Clear"], widgets), put_object(item, NULL), flow.jump("sleep")),
        ("end", ret(), old[-1])
    ])
    finish(asset, graph, flow.assemble(groups), initial,
           ["ArrayProperty", "BoolProperty", "ObjectProperty", "PerkAsset", "MenuItems",
            "MenuIndex", "MenuRead", "MenuOptions", "MenuItem", "IsOnSpaceRig", *OPTIONS])
