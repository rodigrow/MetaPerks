"""Mission-only effects. Never write to a character's saved loadout."""
import diagnostics
from copy import deepcopy
from blueprint import (Flow, append_property, exported, finish, instance, integer, local_ref,
                       local_value, member, method, native, obj, op, path_class, put,
                       put_object, static)
from graphs import ENGINE, NULL, SELF, UMG, MissionGraph, fields
from hud import apply_layout


def cleanup_host(asset, flow):
    cls = asset["Exports"][2]
    append_property(cls, "HostStatusWidget", fields(flow.graph)["PerkStatusWidget"], "CPF_Transient")
    cls["CreateBeforeSerializationDependencies"].append(-99)
    flow.names.append("HostStatusWidget")
    flow.insert(112, put_object(instance("HostStatusWidget"), local_ref("PerkStatusWidget")))
    end = exported(asset, "ReceiveEndPlay")[1]
    remove = native(asset, UMG, "Widget", ["RemoveFromParent"])["RemoveFromParent"]
    valid = native(asset, ENGINE, "KismetSystemLibrary", ["IsValid"])["IsValid"]
    old = end["ScriptBytecode"]
    # The original two branches skip the shared cooldown restore. Both must
    # still reach widget cleanup, even if Dash was in the player's loadout.
    cleanup = Flow(old)
    target = instance("HostStatusWidget")
    steps = [("original", cleanup.preserve(old[0]), cleanup.preserve(old[1]), old[2]),
             (3, cleanup.branch(static(valid, target), "return"), method(target, remove),
              put_object(target, NULL)), ("return", *old[-2:])]
    finish(asset, end, cleanup.assemble(steps), flow.initial)


def host(asset):
    flow = MissionGraph(asset)
    code = flow.original
    # Mod Hub discovers actors implementing IHubMod in each world.
    hub_actor = path_class(asset, "/Game/DRGDashTrace/InitSpacerig", "InitSpacerig_C")
    spawn = deepcopy(code[159]["AssignmentExpression"]["Target"])
    spawn["Parameters"][1] = obj(hub_actor)
    spawn["Parameters"][-1] = NULL
    transform = spawn["Parameters"][2]
    finish_spawn = native(asset, ENGINE, "GameplayStatics", ["FinishSpawningActor"])["FinishSpawningActor"]
    actor = local_ref("ScannedActor")
    flow.insert(145, put_object(actor, spawn), static(finish_spawn, actor, transform), put_object(actor, NULL))
    player = native(asset, ENGINE, "GameplayStatics", ["GetPlayerCharacter"])["GetPlayerCharacter"]
    flow.replace(4, put_object(code[4]["VariableExpression"], static(player, SELF, integer(0))))
    # The player may already be using their native Iron Will slot.
    flow.replace(62, flow.jump(78))
    # Remove all four chat branches and their game-state queries. The old
    # startup delay resumed inside a chat branch before entering pawn lookup.
    for i in range(78, 108):
        flow.replace(i)
    flow.replace(106, flow.delay(4, 2.0, 88423002))
    flow.replace(107, op("EX_PopExecutionFlow"))
    # Read the host's choices once for this mission, including late joins.
    for i in range(162, 171):
        flow.replace(i)
    flow.replace(147, *code[162:164], flow.branch(code[164]["BooleanExpression"], 148),
                 *passive_bits(flow, code))
    flow.replace(148, flow.delay(149, 2.0, 88423001), flow.jump(106))
    clear = native(asset, ENGINE, "KismetArrayLibrary", ["Array_Clear"])["Array_Clear"]
    flow.insert(179, static(clear, local_ref("ConnectedPawns")),
                *[put_object(local_ref(n), NULL) for n in ("ScannedActor", "ScannedPlayer", "GuestWorker")])
    apply_layout(flow, 113, 114)
    diagnostics.attach(flow, False)
    cache_status(flow, False)
    cleanup_host(asset, flow)
    flow.compile()


def passive_bits(flow, code):
    select = native(flow.asset, ENGINE, "KismetMathLibrary", ["SelectInt"])["SelectInt"]
    add = native(flow.asset, ENGINE, "KismetMathLibrary", ["Add_IntInt"])["Add_IntInt"]
    mask = local_ref("TeamPassiveMask")
    for i, bit in zip((165, 167, 169), (2, 4, 8)):
        choice = static(select, integer(bit), integer(0), code[i]["BooleanExpression"])
        yield put(mask, static(add, mask, choice))


def guest(asset):
    flow = MissionGraph(asset)
    code = flow.original
    character = local_ref("K2Node_DynamicCast_AsPlayer_Character")
    owner = local_ref("OwningController")
    valid = native(asset, ENGINE, "KismetSystemLibrary", ["IsValid"])["IsValid"]
    math = native(asset, ENGINE, "KismetMathLibrary",
                  ["Greater_IntInt", "Less_IntInt", "Add_IntInt", "EqualEqual_ObjectObject"])
    props = fields(flow.graph)
    attempts = local_value(flow.graph, "SettleTicks", props["EntryPoint"])
    flow.names.append("SettleTicks")
    # A joining client can receive its worker before possession or inventory.
    # Check twice after possession before touching the transient perk list.
    target = fields(asset["Exports"][2])["TargetPlayer"]
    target["BlueprintReplicationCondition"] = "COND_None"
    flow.insert(11, flow.branch(code[40]["BooleanExpression"], 2),
                put(attempts, static(math["Add_IntInt"], attempts, integer(1))),
                flow.branch(static(math["Greater_IntInt"], attempts, integer(2)), 2))
    # On a pawn handoff retire the old worker and let the host scan replace it.
    flow.replace(8, flow.branch(code[8]["BooleanExpression"], 53))
    flow.insert(52, flow.branch(code[8]["BooleanExpression"], 55))
    remove = native(asset, ENGINE, "KismetArrayLibrary", ["Array_RemoveItem"])["Array_RemoveItem"]
    flow.names.extend(["Tags", "MetaPerksGuestConfigured"])
    flow.replace(55, flow.branch(static(valid, character), "destroy"),
                 static(remove, member(character, -5, "Tags"), op("EX_NameConst", Value="MetaPerksGuestConfigured")),
                 flow.jump("destroy"))
    flow.extra.append(("destroy", code[55], flow.jump(56)))
    flow.replace(40, flow.branch(code[40]["BooleanExpression"], 2))
    flow.replace(42, flow.branch(code[42]["BooleanExpression"], 2))
    # Don't block local initialization on a server acknowledgement.
    flow.insert(58, flow.branch(static(valid, code[58]["Expression"]["Parameters"][1]), 2),
                flow.branch(code[61]["BooleanExpression"], 2))
    flow.replace(61)
    # Replicated charge counts do not initialize local input or status effects.
    flow.replace(64)
    flow.replace(71, flow.branch(code[71]["BooleanExpression"]["Parameters"][0], 73))
    flow.replace(76)
    iron_equipped = code[84]["BooleanExpression"]["Parameters"][0]
    flow.replace(84, flow.branch(iron_equipped, "check_spent"))
    flow.extra.append(("check_spent", flow.branch(code[132]["BooleanExpression"], 86), flow.jump(95)))
    flow.replace(86, flow.branch(code[86]["BooleanExpression"], 2))
    flow.replace(88, flow.branch(code[88]["BooleanExpression"], 2))
    # A late inventory snapshot may replace the transient list. Restore only
    # missing entries for the first 16s. Never reset a timer or a used charge.
    checks = local_value(flow.graph, "JoinChecks", props["EntryPoint"])
    ticks = local_value(flow.graph, "JoinTicks", props["EntryPoint"])
    flow.names.extend(["JoinChecks", "JoinTicks"])
    flow.replace(105, flow.branch(static(valid, owner), 147),
                flow.branch(static(valid, character), 147), flow.branch(code[8]["BooleanExpression"], 147),
                flow.branch(static(math["Less_IntInt"], checks, integer(8)), "prompt"),
                put(ticks, static(math["Add_IntInt"], ticks, integer(1))),
                flow.branch(static(math["Greater_IntInt"], ticks, integer(7)), "prompt"),
                put(ticks, integer(0)), put(checks, static(math["Add_IntInt"], checks, integer(1))),
                flow.branch(code[9]["BooleanExpression"], "prompt"),
                flow.branch(instance("ServerPerksReady"), "retry_rpc"), flow.jump("repair"))
    flow.extra.extend([
        ("retry_rpc", code[59], flow.jump("repair")),
        ("repair", code[58], flow.branch(code[71]["BooleanExpression"]["Parameters"][0], "dash"),
         flow.jump("iron")),
        ("dash", *code[73:76]),
        ("iron", flow.branch(iron_equipped, "unspent"), flow.jump("prompt")),
        ("unspent", flow.branch(code[132]["BooleanExpression"], "restore"), flow.jump("prompt")),
        ("restore", *code[92:95]),
        ("prompt", flow.preserve(code[105]), flow.jump(106)),
    ])
    flow.replace(99, flow.branch(code[99]["BooleanExpression"], "retry_hud"))
    flow.replace(104, flow.branch(code[104]["BooleanExpression"], "retry_hud"))
    flow.extra.append(("retry_hud", flow.delay(97, 1.0, 88422005), op("EX_PopExecutionFlow")))
    apply_layout(flow, 101, 102)
    diagnostics.attach(flow, True)
    cache_status(flow, True)
    flow.compile()


def cache_status(flow, is_guest):
    """Keep polling input state, rebuild text only on visible changes."""
    math = native(flow.asset, ENGINE, "KismetMathLibrary", ["EqualEqual_IntInt", "FCeil", "Add_IntInt"])
    template = fields(flow.graph)["EntryPoint"]
    dash = local_value(flow.graph, "LastDashLabel", template)
    iron = local_value(flow.graph, "LastIronLabel", template)
    flow.names.extend(["LastDashLabel", "LastIronLabel"])
    seconds = static(math["FCeil"], local_ref("DashSecondsLeft"))
    countdown = static(math["Add_IntInt"], seconds, integer(2))
    for idx, end, label, value in (
        (126 if is_guest else 128, 131 if is_guest else 133, dash, countdown),
        (129 if is_guest else 131, 131 if is_guest else 133, dash, integer(1)),
        *[(idx, 146 if is_guest else 143, iron, integer(i))
          for i, idx in enumerate((133, 137, 140, 143) if is_guest else (134, 138, 141), 1)]
    ):
        changed = "render" + str(idx)
        flow.extra.append((changed, put(label, value), *flow.blocks[idx], flow.jump(idx + 1)))
        flow.replace(idx, flow.branch(static(math["EqualEqual_IntInt"], label, value), changed), flow.jump(end))
