"""Local, single-record diagnostics for the Mod Hub page. No chat or player data."""
from blueprint import (append_property, field, integer, local, local_value, member, method,
                       native, obj, op, put, put_object, static)
from graphs import ENGINE, UMG, fields

SLOT = "MetaPerks_LastMission"
RESULT = "MissionStage"
LABEL = "MissionDiagnostics"
STAGES = {
    1: "Host: waiting for the local player",
    2: "Host: Dash and Iron Will setup complete",
    3: "Guest: waiting for the local player",
    4: "Guest: local setup complete, waiting for host",
    5: "Guest: local setup and host sync complete",
    6: "Host: Dash registration failed",
    7: "Host: Iron Will registration not confirmed",
}


def add_result_type(settings, mission):
    cls = settings["Exports"][0]
    append_property(cls, RESULT, fields(mission["Exports"][0])["EntryPoint"], "CPF_SaveGame")


def attach(flow, guest):
    asset = flow.asset
    api = native(asset, ENGINE, "GameplayStatics", ["CreateSaveGameObject", "SaveGameToSlot"])
    valid = native(asset, ENGINE, "KismetSystemLibrary", ["IsValid"])["IsValid"]
    record = local(flow.graph, 1, "MissionRecord", -68)
    stage = member(record, -68, RESULT)
    names = ["MissionRecord", RESULT, "LastStage"]
    previous = local_value(flow.graph, "LastStage", fields(flow.graph)["EntryPoint"])
    eq = native(asset, ENGINE, "KismetMathLibrary", ["EqualEqual_IntInt"])["EqualEqual_IntInt"]
    flow.names.extend(names)

    def store(number, next_label):
        label = "record" + str(number)
        flow.extra.append((label,
            put_object(record, op("EX_DynamicCast", ClassPtr=-68, Target=static(api["CreateSaveGameObject"], obj(-68)))),
            flow.branch(static(valid, record), next_label),
            put(stage, integer(number), field(-68, RESULT)),
            static(api["SaveGameToSlot"], record, op("EX_StringConst", Value=SLOT), integer(0)),
            put(previous, integer(number)), put_object(record, op("EX_NoObject")), flow.jump(next_label)))
        return flow.branch(static(eq, previous, integer(number)), label)

    if guest:
        # Only the owning client records guest state. Never change the host's record.
        flow.extra.append(("guest_start", store(3, "lookup"), flow.jump("lookup")))
        flow.replace(4, flow.branch(flow.original[11]["BooleanExpression"], "guest_start"), flow.jump("lookup"))
        flow.extra.append(("lookup", flow.original[4], flow.jump(5)))
        flow.replace(95, store(4, "create_hud"), flow.jump("create_hud"))
        flow.extra.append(("create_hud", flow.preserve(flow.original[95]), flow.jump(96)))
        flow.replace(131, flow.branch(flow.original[131]["BooleanExpression"], 143), store(5, 132))
    else:
        flow.replace(146, store(1, "begin_host"), flow.jump("begin_host"))
        flow.extra.append(("begin_host", flow.preserve(flow.original[146]), flow.jump(147)))
        for i, number in ((78, 2), (86, 7), (94, 6)):
            flow.replace(i, store(number, 108), flow.jump(108))


def show(page, index, fn, flow):
    valid = native(page, ENGINE, "KismetSystemLibrary", ["IsValid"])["IsValid"]
    read = native(page, ENGINE, "GameplayStatics", ["LoadGameFromSlot"])["LoadGameFromSlot"]
    equal = native(page, ENGINE, "KismetMathLibrary", ["EqualEqual_IntInt"])["EqualEqual_IntInt"]
    convert = native(page, ENGINE, "KismetTextLibrary", ["Conv_StringToText"])["Conv_StringToText"]
    text = native(page, UMG, "TextBlock", ["SetText"])["SetText"]
    label = op("EX_InstanceVariable", Variable=field(6, LABEL))
    record = local(fn, index, "LastMission", -26)
    groups = [("report", put_object(record, op("EX_DynamicCast", ClassPtr=-26,
               Target=static(read, op("EX_StringConst", Value=SLOT), integer(0)))),
               flow.branch(static(valid, record), "end"))]
    for number, message in STAGES.items():
        next_label = number + 1 if number < len(STAGES) else "end"
        groups.append((number, flow.branch(static(equal, member(record, -26, RESULT), integer(number)), next_label),
                       method(label, text, static(convert, op("EX_StringConst", Value=message))), flow.jump("end")))
    return groups
