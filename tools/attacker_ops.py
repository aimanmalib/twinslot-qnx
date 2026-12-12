# SPDX-License-Identifier: Apache-2.0
"""Mutation operators of the twinslot attacker (tools/attacker.py).

An attack package is a list of operations applied to a copy of the base
scenario (scenarios/attacks/update-ok). The attacker controls only what the
update server sends: files under repo/. It never touches what the vehicle
already holds (trusted/, installed/) or its clock (scenario.conf).

Every operation is plain data ({"op": name, ...params}), checked against
SCHEMA before use, so the same validator guards the seeded generator and
proposals read from a language model.
"""
import json
import pathlib
import random
import shutil

REPOS = ("director", "image")
ROLES = ("timestamp", "snapshot", "targets")
IMAGE = "image/targets/vehicle-app"

# name -> {param: (type, low, high)} ; type "repo", "role", "int", "str", "path", "value"
SCHEMA = {
    "image-flip": {"offset": ("int", 0, 1 << 20), "xor": ("int", 1, 255)},
    "image-append": {"bytes": ("int", 1, 1 << 20)},
    "image-truncate": {"bytes": ("int", 1, 1 << 20)},
    "image-replace": {"seed": ("int", 0, 1 << 31)},
    "field-set": {"repo": ("repo",), "role": ("role",), "path": ("path",), "value": ("value",)},
    "sig-drop": {"repo": ("repo",), "role": ("role",), "index": ("int", 0, 7)},
    "sig-corrupt": {"repo": ("repo",), "role": ("role",), "index": ("int", 0, 7), "pos": ("int", 0, 127)},
    "sig-duplicate": {"repo": ("repo",), "role": ("role",)},
    "signer-swap": {"repo": ("repo",), "role": ("role",), "index": ("int", 0, 7), "to": ("int", 0, 63)},
    "file-delete": {"repo": ("repo",), "role": ("role",)},
    "file-swap": {"repo": ("repo",), "role": ("role",), "from": ("role",)},
    "cross-repo": {"role": ("role",), "to": ("repo",)},
    "json-truncate": {"repo": ("repo",), "role": ("role",), "keep": ("int", 0, 99)},
    "json-garbage": {"repo": ("repo",), "role": ("role",), "at": ("int", 0, 1 << 16), "text": ("str", 1, 64)},
    "json-dup-key": {"repo": ("repo",), "role": ("role",), "key": ("str", 1, 32), "value": ("int", 0, 1 << 40)},
    "file-bloat": {"repo": ("repo",), "role": ("role",), "over": ("int", 1, 1 << 16)},
    "old-replay": {"repo": ("repo",), "role": ("role",)},
    "root-replay": {"repo": ("repo",)},
    "root-forge": {"repo": ("repo",), "version": ("int", 0, 1 << 20)},
}
OPS = tuple(SCHEMA)


class SchemaError(ValueError):
    pass


def validate(op):
    """Raise SchemaError unless op is a known operation with in-range params."""
    if not isinstance(op, dict) or op.get("op") not in SCHEMA:
        raise SchemaError("unknown operation: %r" % (op.get("op") if isinstance(op, dict) else op))
    spec = SCHEMA[op["op"]]
    extra = set(op) - set(spec) - {"op"}
    if extra:
        raise SchemaError("%s: unexpected %s" % (op["op"], ", ".join(sorted(extra))))
    for name, rule in spec.items():
        if name not in op:
            raise SchemaError("%s: missing %s" % (op["op"], name))
        v, kind = op[name], rule[0]
        if kind == "repo" and v not in REPOS or kind == "role" and v not in ROLES:
            raise SchemaError("%s: bad %s %r" % (op["op"], name, v))
        if kind == "int" and (type(v) is not int or not rule[1] <= v <= rule[2]):
            raise SchemaError("%s: %s must be an integer in %d..%d" % (op["op"], name, rule[1], rule[2]))
        if kind == "str" and (not isinstance(v, str) or not rule[1] <= len(v) <= rule[2] or not v.isprintable()):
            raise SchemaError("%s: %s must be %d..%d printable characters" % (op["op"], name, rule[1], rule[2]))
        if kind == "path" and (not isinstance(v, list) or not 1 <= len(v) <= 4 or
                               not all(isinstance(p, (str, int)) and type(p) is not bool for p in v)):
            raise SchemaError("%s: path must be 1..4 keys" % op["op"])
        if kind == "value" and (type(v) not in (int, str) or isinstance(v, str) and len(v) > 128 or
                                type(v) is int and not 0 <= v < 1 << 62):
            raise SchemaError("%s: value must be a small integer or string" % op["op"])
    return op


def validate_package(ops):
    if not isinstance(ops, list) or not 1 <= len(ops) <= 4:
        raise SchemaError("a package is a list of 1..4 operations")
    return [validate(op) for op in ops]


def _dump(obj):
    """Same layout as tools/ts-repo: compact JSON and one newline."""
    return json.dumps(obj, separators=(",", ":"), ensure_ascii=False).encode() + b"\n"


def _noise(seed, n):
    rng = random.Random(seed)
    return bytes(rng.getrandbits(8) for _ in range(n))


def _meta(repo, role):
    return "%s/%s.json" % (repo, role)


class Tree:
    """repo/ files of one scenario held in memory: relative path -> bytes."""

    def __init__(self, base):
        self.base = pathlib.Path(base)
        root = self.base / "repo"
        self.files = {p.relative_to(root).as_posix(): p.read_bytes()
                      for p in sorted(root.rglob("*")) if p.is_file()}
        self.old = {"%s/%s.json" % (r, n): (self.base / "trusted" / r / ("%s.json" % n)).read_bytes()
                    for r in REPOS for n in ROLES}
        self.signers = sorted({s["signer"] for raw in self.files.values() if raw[:1] == b"{"
                               for s in json.loads(raw).get("signatures", [])})
        self.initial = dict(self.files)

    def changed(self):
        return self.files != self.initial

    def json(self, rel):
        raw = self.files.get(rel)
        if raw is None:
            return None
        try:
            obj = json.loads(raw)
        except ValueError:
            return None
        return obj if _dump(obj) == raw else None

    def write(self, dest):
        dest = pathlib.Path(dest)
        shutil.copytree(self.base, dest)
        shutil.rmtree(dest / "repo")
        for rel, raw in self.files.items():
            p = dest / "repo" / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(raw)


def _sigs(tree, op):
    rel = _meta(op["repo"], op["role"])
    obj = tree.json(rel)
    if obj is None or not obj.get("signatures"):
        return rel, None, None
    return rel, obj, obj["signatures"]


def apply(tree, op, max_meta_bytes):
    """Apply one validated operation to tree. Operations that cannot apply
    (file already gone, nothing to change) leave the tree as it was."""
    name, f = op["op"], tree.files
    if name.startswith("image-") and IMAGE in f:
        img = f[IMAGE]
        if name == "image-flip" and img:
            i = op["offset"] % len(img)
            f[IMAGE] = img[:i] + bytes([img[i] ^ op["xor"]]) + img[i + 1:]
        elif name == "image-append":
            f[IMAGE] = img + _noise(op["bytes"], op["bytes"])
        elif name == "image-truncate":
            f[IMAGE] = img[:max(0, len(img) - op["bytes"])]
        elif name == "image-replace":
            f[IMAGE] = _noise(op["seed"], len(img))
    elif name == "field-set":
        rel = _meta(op["repo"], op["role"])
        obj = tree.json(rel)
        node = obj["signed"] if obj else None
        for key in op["path"][:-1]:
            node = _child(node, key)
        last = op["path"][-1]
        if isinstance(node, dict) and isinstance(last, str):
            node[last] = op["value"]
            f[rel] = _dump(obj)
        elif isinstance(node, list) and isinstance(last, int) and 0 <= last < len(node):
            node[last] = op["value"]
            f[rel] = _dump(obj)
    elif name.startswith("sig") or name == "signer-swap":
        rel, obj, sigs = _sigs(tree, op)
        if sigs is None:
            return
        i = op.get("index", 0) % len(sigs)
        if name == "sig-drop":
            del sigs[i]
        elif name == "sig-corrupt":
            s = sigs[i]["sig"]
            p = op["pos"] % len(s)
            sigs[i]["sig"] = s[:p] + ("0" if s[p] != "0" else "1") + s[p + 1:]
        elif name == "sig-duplicate":
            obj["signatures"] = [dict(sigs[0]) for _ in sigs]
        else:
            others = [s for s in tree.signers if s != sigs[i]["signer"]]
            sigs[i]["signer"] = others[op["to"] % len(others)]
        f[rel] = _dump(obj)
    elif name == "file-delete":
        f.pop(_meta(op["repo"], op["role"]), None)
    elif name == "file-swap":
        src = f.get(_meta(op["repo"], op["from"]))
        if src is not None:
            f[_meta(op["repo"], op["role"])] = src
    elif name == "cross-repo":
        src = f.get(_meta("image" if op["to"] == "director" else "director", op["role"]))
        if src is not None:
            f[_meta(op["to"], op["role"])] = src
    elif name.startswith("json-") or name == "file-bloat":
        rel = _meta(op["repo"], op["role"])
        raw = f.get(rel)
        if raw is None:
            return
        if name == "json-truncate":
            f[rel] = raw[:len(raw) * op["keep"] // 100]
        elif name == "json-garbage":
            at = op["at"] % (len(raw) + 1)
            f[rel] = raw[:at] + op["text"].encode() + raw[at:]
        elif name == "json-dup-key":
            mark = b'{"signed":{'
            if raw.startswith(mark):
                f[rel] = mark + _dump({op["key"]: op["value"]})[1:-1] + b"," + raw[len(mark):]
        else:
            f[rel] = raw + b" " * max(0, max_meta_bytes + op["over"] - len(raw))
    elif name == "old-replay":
        rel = _meta(op["repo"], op["role"])
        f[rel] = tree.old[rel]
    elif name.startswith("root-"):
        src = f.get("%s/1.root.json" % op["repo"])
        if src is None:
            return
        if name == "root-forge":
            obj = json.loads(src)
            obj["signed"]["version"] = op["version"]
            src = _dump(obj)
        f["%s/2.root.json" % op["repo"]] = src


def _child(node, key):
    if isinstance(node, dict) and isinstance(key, str):
        return node.get(key)
    if isinstance(node, list) and isinstance(key, int) and 0 <= key < len(node):
        return node[key]
    return None


def materialize(base, ops, max_meta_bytes):
    """Return the repo/ tree of base with ops applied (ops validated first).
    An empty list is the control package: the untouched release."""
    tree = Tree(base)
    for op in validate_package(ops) if ops else []:
        apply(tree, op, max_meta_bytes)
    return tree


def random_op(rng, name, tree):
    """Draw parameters for one operation from rng (the seeded generator)."""
    repo, role = rng.choice(REPOS), rng.choice(ROLES)
    if name == "field-set":
        obj = tree.json(_meta(repo, role))
        paths = list(_leaves(obj["signed"], [])) if obj else [["version"]]
        path = rng.choice(paths)
        value = rng.choice([0, 1, 3, 99, 1 << 40, "x", "evil"])
        return {"op": name, "repo": repo, "role": role, "path": path, "value": value}
    out = {"op": name}
    for param, rule in SCHEMA[name].items():
        kind = rule[0]
        if kind == "repo":
            out[param] = repo
        elif kind == "role":
            out[param] = role if param == "role" else rng.choice([r for r in ROLES if r != role])
        elif kind == "int":
            out[param] = rng.randint(rule[1], min(rule[2], 4096))
        else:
            out[param] = rng.choice(["}", "null", "\\u0000", "{\"a\":1}", "]]", "version", "_type"])
    if name == "root-forge" and out["version"] == 1:
        out["version"] = 2
    return out


def _leaves(node, path):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _leaves(v, path + [k])
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _leaves(v, path + [i])
    else:
        yield path
