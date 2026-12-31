"""Small UE4.27 Blueprint assembler for the Meta Perks graphs."""
import copy
import struct


def token(expression):
    return expression["$type"].rsplit(".", 1)[-1].split(",")[0]


# Sizes include the opcode, expanded VM pointers and argument terminators.
FIXED_SIZES = {
    "EX_NoObject": 1, "EX_ByteConst": 2,
    "EX_EndOfScript": 1, "EX_False": 1, "EX_FloatConst": 5, "EX_InstanceVariable": 9,
    "EX_IntConst": 5, "EX_Jump": 5, "EX_LocalVariable": 9, "EX_LocalOutVariable": 9,
    "EX_NameConst": 13, "EX_Nothing": 1, "EX_ObjectConst": 9,
    "EX_PopExecutionFlow": 1, "EX_PushExecutionFlow": 5,
    "EX_Self": 1, "EX_SkipOffsetConst": 5, "EX_True": 1,
}
CHILDREN = {
    "EX_ComputedJump": (1, ["CodeOffsetExpression"]),
    "EX_Context": (13, ["ObjectExpression", "ContextExpression"]),
    "EX_DynamicCast": (9, ["Target"]),
    "EX_ObjToInterfaceCast": (9, ["Target"]),
    "EX_JumpIfNot": (5, ["BooleanExpression"]),
    "EX_Let": (9, ["Variable", "Expression"]),
    "EX_LetBool": (1, ["VariableExpression", "AssignmentExpression"]),
    "EX_LetObj": (1, ["VariableExpression", "AssignmentExpression"]),
    "EX_LetValueOnPersistentFrame": (9, ["AssignmentExpression"]),
    "EX_PopExecutionFlowIfNot": (1, ["BooleanExpression"]),
    "EX_PrimitiveCast": (2, ["Target"]),
    "EX_Return": (1, ["ReturnExpression"]),
    "EX_StructMemberContext": (9, ["StructExpression"]),
}


def size(expression):
    kind = token(expression)
    if kind in FIXED_SIZES:
        return FIXED_SIZES[kind]
    if kind in CHILDREN:
        base_size, fields = CHILDREN[kind]
        return base_size + sum(size(expression[field]) for field in fields)
    if kind in ("EX_CallMath", "EX_FinalFunction", "EX_LocalFinalFunction"):
        return 10 + sum(map(size, expression["Parameters"]))
    if kind in ("EX_VirtualFunction", "EX_LocalVirtualFunction"):
        return 14 + sum(map(size, expression["Parameters"]))
    if kind == "EX_StructConst":
        return 14 + sum(map(size, expression["Value"]))
    if kind == "EX_StringConst":
        return 2 + len(expression["Value"].encode("ascii"))
    if kind == "EX_ArrayConst":
        return 14 + sum(map(size, expression["Elements"]))
    if kind == "EX_TextConst":
        value = expression["Value"]
        if value["TextLiteralType"] == "Empty":
            return 2
        assert value["TextLiteralType"] == "LocalizedText"
        return 2 + sum(size(value[key]) for key in ("LocalizedSource", "LocalizedKey", "LocalizedNamespace"))
    raise ValueError(kind)


def op(kind, **fields):
    return {"$type": "UAssetAPI.Kismet.Bytecode.Expressions." + kind + ", UAssetAPI", **fields}


def field(owner=0, name=None):
    return {
        "$type": "UAssetAPI.Kismet.Bytecode.KismetPropertyPointer, UAssetAPI",
        "New": {
            "$type": "UAssetAPI.UnrealTypes.FFieldPath, UAssetAPI",
            "ResolvedOwner": owner,
            "Path": [name] if name else [],
        },
    }


def call(kind, function, *arguments):
    return op(kind, StackNode=function, Parameters=list(arguments))


def context(target, expression, result=None):
    return op(
        "EX_Context",
        ObjectExpression=target,
        Offset=size(expression),
        PropertyType=0,
        RValuePointer=result or field(),
        ContextExpression=expression,
    )


def member(target, owner, name):
    prop = field(owner, name)
    return context(target, op("EX_InstanceVariable", Variable=prop), prop)


def offsets(code):
    locations = {}
    address = 0
    for expression in code:
        locations[id(expression)] = address
        address += size(expression)
    return locations, address


def add_import(asset, name, kind, outer=0, class_package="/Script/CoreUObject"):
    existing = [i for i, item in enumerate(asset["Imports"]) if item["ObjectName"] == name
                and item["ClassName"] == kind and item["OuterIndex"] == outer]
    if existing:
        return -existing[0] - 1
    asset["Imports"].append({
        "$type": "UAssetAPI.Import, UAssetAPI",
        "ObjectName": name,
        "OuterIndex": outer,
        "ClassPackage": class_package,
        "ClassName": kind,
        "PackageName": None,
        "bImportOptional": False,
    })
    return -len(asset["Imports"])


def exported(asset, name):
    for index, entry in enumerate(asset["Exports"], 1):
        if entry["ObjectName"] == name:
            return index, entry
    raise ValueError(name)


def finish(asset, export, code, initial_imports, names=()):
    export["ScriptBytecode"] = code
    export["ScriptBytecodeSize"] = offsets(code)[1]
    dependencies = export["CreateBeforeSerializationDependencies"]
    for index in range(-initial_imports - 1, -len(asset["Imports"]) - 1, -1):
        if index not in dependencies:
            dependencies.append(index)
    values = [value for item in asset["Imports"] for value in
              (item["ObjectName"], item["ClassName"], item["ClassPackage"])]
    for name in values + list(names):
        if name not in asset["NameMap"]:
            asset["NameMap"].append(name)


def path_class(asset, package, name, kind="BlueprintGeneratedClass", class_package="/Script/Engine"):
    package_index = add_import(asset, package, "Package")
    return add_import(asset, name, kind, package_index, class_package)


def native(asset, package, class_name, names):
    package_index = add_import(asset, package, "Package")
    owner = add_import(asset, class_name, "Class", package_index)
    return {name: add_import(asset, name, "Function", owner) for name in names}


def ret():
    return op("EX_Return", ReturnExpression=op("EX_Nothing"))


def local(declaration, owner, name, cls):
    declaration["LoadedProperties"].append({
        "$type": "UAssetAPI.FieldTypes.FObjectProperty, UAssetAPI",
        "PropertyClass": cls, "ArrayDim": "TArray", "ElementSize": 8,
        "PropertyFlags": "CPF_None", "RepIndex": 0, "RepNotifyFunc": "None",
        "BlueprintReplicationCondition": "COND_None", "RawValue": None,
        "SerializedType": "ObjectProperty", "Name": name, "Flags": "RF_Public", "MetaDataMap": None,
    })
    return op("EX_LocalVariable", Variable=field(owner, name))


def integer(value):
    return op("EX_IntConst", Value=value)


def real(value):
    return op("EX_FloatConst", Value=struct.unpack("<f", struct.pack("<f", value))[0] if value else "+0")


def obj(index):
    return op("EX_ObjectConst", Value=index)


def static(index, *args):
    return call("EX_CallMath", index, *args)


def method(target, index, *args):
    return context(target, call("EX_FinalFunction", index, *args))


def put(target, source, pointer=None):
    return op("EX_Let", Value=pointer or target["Variable"], Variable=target, Expression=source)


def put_object(target, source):
    return op("EX_LetObj", VariableExpression=target, AssignmentExpression=source)


def put_bool(target, source):
    return op("EX_LetBool", VariableExpression=target, AssignmentExpression=source)


def local_value(graph, name, template):
    append_property(graph, name, template, "CPF_None")
    return op("EX_LocalVariable", Variable=field(1, name))


def append_property(owner, name, template, flags, **kwargs):
    value = copy.deepcopy(template)
    value.update(Name=name, PropertyFlags=flags, **kwargs)
    owner["LoadedProperties"].append(value)
    return value


def local_ref(name):
    return op("EX_LocalVariable", Variable=field(1, name))


def instance(name):
    return op("EX_InstanceVariable", Variable=field(3, name))


def body(asset):
    return asset["Exports"][0]["ScriptBytecode"]


class Flow:
    def __init__(self, original):
        self.original = original
        self.targets = {}
        position = 0
        for index, expr in enumerate(original):
            self.targets[position] = index
            position += size(expr)
        self.fixups = []

    def link(self, expr, key, target):
        self.fixups.append((expr, key, target))
        return expr

    def jump(self, target):
        return self.link(op("EX_Jump", CodeOffset=0), "CodeOffset", target)

    def branch(self, condition, target):
        return self.link(op("EX_JumpIfNot", CodeOffset=0, BooleanExpression=condition), "CodeOffset", target)

    def push(self, target):
        return self.link(op("EX_PushExecutionFlow", PushingAddress=0), "PushingAddress", target)

    def delay(self, target, interval, uuid):
        expr = copy.deepcopy(self.original[2])
        expr["Parameters"][1] = real(interval)
        latent = expr["Parameters"][2]["Value"]
        latent[1]["Value"] = uuid
        self.link(latent[0], "Value", target)
        return expr

    def preserve(self, expr, replacements=None):
        replacements = replacements or {}
        for key in ("PushingAddress", "CodeOffset"):
            if key in expr:
                index = self.targets[expr[key]]
                self.link(expr, key, replacements.get(index, index))
        return expr

    def assemble(self, groups):
        program = []
        addresses = {}
        position = 0
        for label, *code in groups:
            addresses[label] = position
            for expr in code:
                program.append(expr)
                position += size(expr)
        for expr, key, target in self.fixups:
            expr[key] = addresses[target]
        return program
