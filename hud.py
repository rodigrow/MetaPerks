"""Local Mod Hub controls and a DPI-independent two-line status widget."""
from copy import deepcopy

import diagnostics
from blueprint import (Flow, add_import, append_property, exported, field, finish,
                       local, local_value, member, method, native, obj, op, path_class, integer, put, put_bool,
                       put_object, real, static)
from graphs import ENGINE, UMG, SELF, fields, load_options, properties

TOGGLES = {"TopLeft": "Top left (default: middle right)", "CustomPosition": "Use custom X and Y"}
SLIDERS = {"HudX": "X", "HudY": "Y", "HudSize": "Scale", "HudAngle": "Rotation"}
DEFAULTS = {"HudX": 0.9, "HudY": 0.5, "HudSize": 0.5, "HudAngle": 0.5}
READY = "HasHudLayout"


def heading_style(page, slot):
    """A warm amber FSlateColor, with an explicit rule to override inherited white."""
    color = deepcopy(properties(slot)["LayoutData"])
    linear = color["Value"][0]
    color.update(Name="ColorAndOpacity", StructType="SlateColor")
    linear.update(Name="SpecifiedColor", StructType="LinearColor")
    common = {k: linear[k] for k in ("ArrayIndex", "PropertyGuid", "IsZero", "PropertyTagFlags",
                                    "PropertyTypeName", "PropertyTagExtensions")}
    linear["Value"] = [{
        **common, "$type": "UAssetAPI.PropertyTypes.Structs.LinearColorPropertyData, UAssetAPI",
        "Name": "SpecifiedColor",
        "Value": {"$type": "UAssetAPI.UnrealTypes.FLinearColor, UAssetAPI",
                  "R": 1.0, "G": 0.375, "B": 0.015625, "A": 1.0}
    }]
    rule = "ESlateColorStylingMode::UseColor_Specified"
    color["Value"] = [linear, {
        **common, "$type": "UAssetAPI.PropertyTypes.Objects.BytePropertyData, UAssetAPI",
        "ByteType": "FName", "Name": "ColorUseRule",
        "EnumType": "ESlateColorStylingMode", "EnumValue": rule
    }]
    for name in ("ColorAndOpacity", "SlateColor", "SpecifiedColor", "LinearColor", "ColorUseRule",
                 "ESlateColorStylingMode", "ByteProperty", rule):
        if name not in page["NameMap"]:
            page["NameMap"].append(name)
    return color


def add_controls(page, settings, mission):
    cls = page["Exports"][5]
    save = settings["Exports"][0]
    boolean = fields(save)["EnableVampire"]
    number = fields(mission["Exports"][0])["DashSecondsLeft"]
    for name in [*TOGGLES, READY, *SLIDERS]:
        append_property(save, name, number if name in SLIDERS else boolean, boolean["PropertyFlags"])
    diagnostics.add_result_type(settings, mission)
    finish(settings, save, [], len(settings["Imports"]), [*TOGGLES, READY, *SLIDERS, "FloatProperty",
                                                         diagnostics.RESULT, "IntProperty"])

    for name in ("ResupplierLabel", "VampireLabel", "BornReadyLabel"):
        box = fields(cls)["BornReadyOption"]
        append_property(cls, name, box, box["PropertyFlags"], PropertyClass=-10)
    cls["CreateBeforeSerializationDependencies"].append(-10)
    panel = page["Exports"][7]
    slots = properties(panel)["Slots"]["Value"]
    slider = add_import(page, "Slider", "Class", -19)
    template = add_import(page, "Default__Slider", "Slider", -19, UMG)
    cls["CreateBeforeSerializationDependencies"].append(slider)

    def add_row_widget(name, x, y, width, label=None, is_slider=False):
        slot = deepcopy(page["Exports"][8])
        widget = deepcopy(page["Exports"][18 if label else 15])
        slot_index = len(page["Exports"]) + 1
        slot["ObjectName"] = "CanvasPanelSlot_" + str(len(slots))
        widget["ObjectName"] = name
        bounds = dict(Left=x, Top=y, Right=width, Bottom=28)
        for prop in properties(slot)["LayoutData"]["Value"][0]["Value"]:
            prop["Value"] = float(bounds[prop["Name"]])
        properties(slot)["Content"]["Value"] = slot_index + 1
        slot["CreateBeforeSerializationDependencies"] = [slot_index + 1]
        properties(widget)["Slot"]["Value"] = slot_index
        widget["CreateBeforeSerializationDependencies"] = [slot_index]
        if label:
            properties(widget)["Text"]["CultureInvariantString"] = label
            if name.endswith("Header"):
                widget["Data"].append(heading_style(page, slot))
            if name == diagnostics.LABEL:
                box = fields(cls)["BornReadyOption"]
                append_property(cls, name, box, box["PropertyFlags"], PropertyClass=widget["ClassIndex"])
                cls["CreateBeforeSerializationDependencies"].append(widget["ClassIndex"])
        else:
            if is_slider:
                widget.update(ClassIndex=slider, TemplateIndex=template,
                              SerializationBeforeCreateDependencies=[slider, template])
            box = fields(cls)["BornReadyOption"]
            append_property(cls, name, box, box["PropertyFlags"], PropertyClass=widget["ClassIndex"])
        page["Exports"].extend([slot, widget])
        page["DependsMap"].extend([[], []])
        panel["CreateBeforeSerializationDependencies"].append(slot_index)
        link = deepcopy(slots[0])
        link.update(Name=str(len(slots)), Value=slot_index)
        slots.append(link)
        if name not in page["NameMap"]:
            page["NameMap"].append(name)

    for slot in page["Exports"][8:14]:
        margin = properties(slot)["LayoutData"]["Value"][0]
        top = next(p for p in margin["Value"] if p["Name"] == "Top")
        top["Value"] += 64
    add_row_widget("PerksHeader", 34, 24, 450, "TEAM PERKS")
    add_row_widget("HostHint", 34, 234, 460, "Set by the mission host")
    add_row_widget("LayoutHeader", 510, 24, 530, "HUD LAYOUT")
    for i, (name, label) in enumerate(TOGGLES.items()):
        add_row_widget(name, 510, 94 + i * 44, 28)
        add_row_widget(name + "Label", 548, 92 + i * 44, 520, label)
    for i, (name, label) in enumerate(SLIDERS.items()):
        add_row_widget(name + "Label", 510, 194 + i * 48, 140, label)
        add_row_widget(name, 664, 196 + i * 48, 330, is_slider=True)
    add_row_widget("DiagnosticHeader", 34, 414, 900, "DIAGNOSTICS   /   LAST MISSION ON THIS PC")
    add_row_widget(diagnostics.LABEL, 34, 472, 1000, "No mission recorded yet")
    for opening in (True, False):
        wire_controls(page, opening, mission)


def wire_controls(page, opening, mission):
    index, fn = exported(page, "HubPageOpened" if opening else "HubPageClosed")
    code = fn["ScriptBytecode"]
    flow = Flow(code)
    check = native(page, UMG, "CheckBox", ["IsChecked", "SetIsChecked"])
    slider = native(page, UMG, "Slider", ["GetValue", "SetValue"])
    widget = native(page, UMG, "Widget", ["SetIsEnabled", "SetToolTipText", "SetRenderOpacity"])
    state_class = add_import(page, "FSDGameState", "Class", add_import(page, "/Script/FSD", "Package"))
    get_state = native(page, ENGINE, "GameplayStatics", ["GetGameState"])["GetGameState"]
    in_rig = member(op("EX_DynamicCast", ClassPtr=state_class, Target=static(get_state, SELF)),
                    state_class, "IsOnSpaceRig")
    settings = op("EX_LocalVariable", Variable=field(index, "TeamSettings"))

    def control(name):
        return op("EX_InstanceVariable", Variable=field(6, name))

    def saved(name):
        return member(settings, -26, name)

    # Each machine owns its preferences. Only the mission host distributes passives.
    if opening:
        convert = native(page, ENGINE, "KismetTextLibrary", ["Conv_StringToText"])["Conv_StringToText"]
        tip = static(convert, op("EX_StringConst", Value="This can only be changed on the Space Rig."))
        locks = []
        for perk in ("Resupplier", "Vampire", "BornReady"):
            option = control(perk + "Option")
            label = control(perk + "Label")
            locks.extend((method(option, widget["SetIsEnabled"], op("EX_False")),
                          method(option, widget["SetToolTipText"], tip),
                          method(label, widget["SetRenderOpacity"], real(0.45)),
                          method(label, widget["SetToolTipText"], tip)))
        groups = [
            ("start", flow.branch(in_rig, "lock"), flow.jump("settings")),
            ("lock", *locks),
            ("settings", code[1], flow.branch(code[2]["BooleanExpression"], "defaults"), *code[3:6],
             flow.branch(saved(READY), "defaults")),
        ]
        for name in TOGGLES:
            groups.append((name, method(control(name), check["SetIsChecked"], saved(name))))
        for name in SLIDERS:
            groups.append((name, method(control(name), slider["SetValue"], saved(name))))
        groups.extend([("done", flow.jump("report")), ("defaults", *[
            method(control(name), slider["SetValue"], real(value)) for name, value in DEFAULTS.items()
        ])])
        groups.extend(diagnostics.show(page, index, fn, flow))
    else:
        groups = [("start", put_object(settings, op("EX_DynamicCast", ClassPtr=-26, Target=load_options(page))),
                   flow.branch(code[2]["BooleanExpression"], "create"), flow.jump("perks")),
                  ("create", code[1], flow.branch(code[2]["BooleanExpression"], "end")),
                  ("perks", flow.branch(in_rig, "layout_options"), *code[3:6]),
                  ("layout_options",)]
        for name in TOGGLES:
            groups.append((name, put_bool(saved(name), method(control(name), check["IsChecked"]))))
        for name in SLIDERS:
            groups.append((name, put(saved(name), method(control(name), slider["GetValue"]), field(-26, name))))
        groups.append(("save", put_bool(saved(READY), op("EX_True")), code[6]))
        groups.extend(refresh_hud(page, fn, index, flow, settings, mission))
    groups.append(("end", *code[-2:]))
    finish(page, fn, flow.assemble(groups), 24, [READY, *TOGGLES, *SLIDERS, diagnostics.RESULT, "LastMission",
                                                  "IsOnSpaceRig", "VisibleStatus", "VisibleStatusWidget", "ArrayProperty"])


def layout_status(status):
    # Local coordinates inside the same 208 x 68 widget at all resolutions.
    for slot, (left, top) in zip(status["Exports"][3:7], [(36, 2), (4, 5), (36, 36), (4, 39)]):
        layout = properties(slot)["LayoutData"]["Value"]
        margin = {p["Name"]: p for p in layout[0]["Value"]}
        margin["Left"]["Value"] = float(left)
        margin["Top"]["Value"] = float(top)
        del layout[1:]  # default top-left anchors


def apply_layout(flow, start, after):
    asset = flow.asset
    widget = op("EX_LocalVariable", Variable=field(1, "PerkStatusWidget"))
    settings = local(flow.graph, 1, "LocalLayout", -68)
    values = {name: local_value(flow.graph, name, fields(flow.graph)["DashSecondsLeft"]) for name in SLIDERS}
    flow.names.extend(["LocalLayout", READY, *SLIDERS, *TOGGLES])
    valid = native(asset, ENGINE, "KismetSystemLibrary", ["IsValid"])["IsValid"]
    setup, render = layout_steps(asset, widget, settings, -68, values, flow)
    flow.blocks[start].extend([
        put_object(settings, op("EX_DynamicCast", ClassPtr=-68, Target=load_options(asset))),
        *setup[:4], flow.branch(static(valid, settings), "layout"),
        flow.branch(member(settings, -68, READY), "layout"), *setup[4:], flow.jump("layout")])
    flow.extra.append(("layout", *render, flow.jump(after)))


def refresh_hud(page, fn, index, flow, settings, mission):
    template = fields(mission["Exports"][0])
    umg = add_import(page, UMG, "Package")
    user_widget = add_import(page, "UserWidget", "Class", umg)
    status = path_class(page, "/Game/DRGDashTrace/WBP_PerkStatus", "WBP_PerkStatus_C",
                        "WidgetBlueprintGeneratedClass", UMG)
    widgets = append_property(fn, "VisibleStatus", template["MissionPerkWidgets"], "CPF_None")
    widgets["Inner"].update(Name="VisibleStatus", PropertyClass=user_widget)
    result = op("EX_LocalVariable", Variable=field(index, "VisibleStatus"))
    widget = local(fn, index, "VisibleStatusWidget", user_widget)
    values = {}
    for name in SLIDERS:
        append_property(fn, name, template["DashSecondsLeft"], "CPF_None")
        values[name] = op("EX_LocalVariable", Variable=field(index, name))
    find = native(page, UMG, "WidgetBlueprintLibrary", ["GetAllWidgetsOfClass"])["GetAllWidgetsOfClass"]
    array = native(page, ENGINE, "KismetArrayLibrary", ["Array_IsValidIndex", "Array_Get"])
    valid = native(page, ENGINE, "KismetSystemLibrary", ["IsValid"])["IsValid"]
    setup, render = layout_steps(page, widget, settings, -26, values, flow)
    return [("refresh", static(find, SELF, result, obj(status), op("EX_True")),
             flow.branch(static(array["Array_IsValidIndex"], result, integer(0)), "end"),
             static(array["Array_Get"], result, integer(0), widget),
             flow.branch(static(valid, widget), "end"), *setup, *render)]


def layout_steps(asset, widget, settings, settings_class, values, flow):
    math = native(asset, ENGINE, "KismetMathLibrary",
                  ["MakeVector2D", "FClamp", "SelectFloat", "Add_FloatFloat", "Multiply_FloatFloat",
                   "Abs", "DegSin", "DegCos"])
    layout = native(asset, UMG, "UserWidget",
                    ["SetAnchorsInViewport", "SetAlignmentInViewport", "SetDesiredSizeInViewport"])
    render = native(asset, UMG, "Widget", ["SetRenderScale", "SetRenderTransformAngle"])
    anchors = add_import(asset, "Anchors", "ScriptStruct", add_import(asset, "/Script/Slate", "Package"))

    def vector(x, y):
        return static(math["MakeVector2D"], x, y)

    def saved(name):
        return member(settings, settings_class, name)

    def choose(flag, on, off):
        return static(math["SelectFloat"], on, off, saved(flag))

    def scaled(name, multiplier, offset):
        product = static(math["Multiply_FloatFloat"], values[name], real(multiplier))
        return static(math["Add_FloatFloat"], product, real(offset))

    setup = [put(values["HudX"], real(1)), put(values["HudY"], real(0.5)),
             put(values["HudSize"], real(0.5)), put(values["HudAngle"], real(0.5))]
    for name, target in values.items():
        value = static(math["FClamp"], saved(name), real(0), real(1))
        if name in ("HudX", "HudY"):
            value = choose("CustomPosition", value, choose("TopLeft", real(0), target))
        setup.append(put(target, value))
    point = vector(values["HudX"], values["HudY"])
    anchor = op("EX_StructConst", Struct=anchors, StructSize=16, Value=[point, point])
    scale = scaled("HudSize", 1, 0.5)
    angle = scaled("HudAngle", 360, -180)

    def alignment(axis, width, height):
        # Use the rotated bounding box to keep the entire widget on screen.
        def mul(x, y):
            return static(math["Multiply_FloatFloat"], x, y)

        def add(x, y):
            return static(math["Add_FloatFloat"], x, y)

        sine = static(math["Abs"], static(math["DegSin"], angle))
        cosine = static(math["Abs"], static(math["DegCos"], angle))
        extent = mul(scale, add(cosine, mul(sine, real(height / width))))
        return add(real(0.5), mul(add(values[axis], real(-0.5)), add(extent, real(24 / width))))

    pivot = vector(alignment("HudX", 208, 68), alignment("HudY", 68, 208))
    return setup, [
                method(widget, layout["SetDesiredSizeInViewport"], vector(real(208), real(68))),
                method(widget, layout["SetAnchorsInViewport"], anchor),
                method(widget, layout["SetAlignmentInViewport"], pivot),
                method(widget, render["SetRenderScale"], vector(scale, scale)),
                method(widget, render["SetRenderTransformAngle"], angle)]
