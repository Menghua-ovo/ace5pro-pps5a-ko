# -*- coding: utf-8 -*-
"""极简 BTF 解析器（BTF v1），仅用标准库。"""
import struct

KIND_NAMES = {0: "UNKN", 1: "INT", 2: "PTR", 3: "ARRAY", 4: "STRUCT", 5: "UNION", 6: "ENUM",
              7: "FWD", 8: "TYPEDEF", 9: "VOLATILE", 10: "CONST", 11: "RESTRICT", 12: "FUNC",
              13: "FUNC_PROTO", 14: "VAR", 15: "DATASEC", 16: "FLOAT", 17: "DECL_TAG",
              18: "TYPE_TAG", 19: "ENUM64"}


class Btf:
    """解析 split BTF（模块 BTF）：类型 ID 与字符串偏移都带基准偏移。

    base_type_id: 模块内第 1 个类型的真实 ID = base_type_id + 1
    base_str_off: 模块字符串在合并字符串表中的起始偏移
    """

    def __init__(self, data, base_type_id=0, base_str_off=0):
        self.base_type_id = base_type_id
        self.base_str_off = base_str_off
        (self.magic, self.version, self.flags, self.hdr_len) = struct.unpack_from("<HBBI", data, 0)
        (type_off, type_len, str_off, str_len) = struct.unpack_from("<IIII", data, 8)
        assert self.magic == 0xEB9F, "bad BTF magic"
        self.strings = data[self.hdr_len + str_off:self.hdr_len + str_off + str_len]
        self.types = [None]
        p = self.hdr_len + type_off
        end = p + type_len
        while p < end:
            name_off, info, size_type = struct.unpack_from("<III", data, p)
            p += 12
            kind = (info >> 24) & 0x1F
            vlen = info & 0xFFFF
            t = {"id": self.base_type_id + len(self.types), "name": self.str(name_off),
                 "kind": kind,
                 "vlen": vlen, "size": size_type, "members": [], "raw": []}
            if kind == 1:  # INT
                t["raw"] = list(struct.unpack_from("<I", data, p)); p += 4
            elif kind == 3:  # ARRAY
                t["raw"] = list(struct.unpack_from("<III", data, p)); p += 12
            elif kind in (4, 5):  # STRUCT/UNION
                for i in range(vlen):
                    m_name, m_type, m_off = struct.unpack_from("<III", data, p)
                    p += 12
                    t["members"].append({"name": self.str(m_name), "type": m_type,
                                         "bitoff": m_off & 0xFFFFFF,
                                         "bitsize": (m_off >> 24) if (info >> 31) else 0})
            elif kind == 6:  # ENUM
                p += 8 * vlen
            elif kind == 13:  # FUNC_PROTO
                p += 8 * vlen
            elif kind == 14:  # VAR
                t["raw"] = list(struct.unpack_from("<I", data, p)); p += 4
            elif kind == 15:  # DATASEC
                for i in range(vlen):
                    t["raw"].append(list(struct.unpack_from("<III", data, p))); p += 12
            elif kind == 17:
                p += 4
            elif kind == 19:
                p += 12 * vlen
            self.types.append(t)

    def str(self, off):
        if off >= self.base_str_off:
            off -= self.base_str_off
        else:
            return "<base_str:%d>" % off
        if off >= len(self.strings):
            return "<bad>"
        # 本模块 BTF 的 name_off 可能落在字符串中段（后缀复用），回退到上一个 NUL 之后
        while off > 0 and self.strings[off - 1] != 0:
            off -= 1
        e = self.strings.find(b"\x00", off)
        return self.strings[off:e].decode("utf-8", "replace")

    def kind_name(self, t):
        return KIND_NAMES.get(t["kind"], str(t["kind"]))

    def get(self, type_id):
        """按真实类型 ID 取类型；模块外的（vmlinux）返回 None。"""
        i = type_id - self.base_type_id
        if 0 <= i < len(self.types):
            return self.types[i]
        return None

    def resolve(self, type_id, depth=0):
        """跳过 typedef/const/volatile/restrict/type_tag，返回 (最终 type, 修饰名列表)"""
        mods = []
        t = self.get(type_id)
        if t is None:
            return {"id": type_id, "kind": 0, "name": "<base:%d>" % type_id, "size": 0}
        while t["kind"] in (8, 9, 10, 11, 18) and depth < 16:
            mods.append(self.kind_name(t))
            if t["size"] == 0:
                break
            nt = self.get(t["size"])
            if nt is None:
                return {"id": t["size"], "kind": 0, "name": "<base:%d>" % t["size"],
                        "size": 0}, mods
            t = nt
            depth += 1
        return t, mods

    def type_str(self, type_id, depth=0):
        if type_id == 0:
            return "void"
        t = self.get(type_id)
        if t is None:
            return "<base:%d>" % type_id
        k = t["kind"]
        if k in (8, 9, 10, 11, 18):
            base, mods = self.resolve(type_id)
            s = self.type_str(base["id"], depth + 1)
            return s
        if k == 2:
            return self.type_str(t["size"], depth + 1) + " *"
        if k == 3:
            elem, idx, nelem = t["raw"]
            return "%s[%d]" % (self.type_str(elem, depth + 1), nelem)
        if k in (4, 5):
            return ("struct " if k == 4 else "union ") + (t["name"] or "<anon>")
        if k == 6:
            return "enum " + (t["name"] or "<anon>")
        if k == 1:
            return (t["name"] or "int")
        if k == 13:
            return "func_proto"
        if k == 12:
            return "func"
        if k == 16:
            return t["name"] or "float"
        if k == 7:
            return "fwd " + (t["name"] or "")
        return self.kind_name(t) + " " + (t["name"] or "")

    def find(self, kind, pattern=None):
        out = []
        for t in self.types[1:]:
            if t["kind"] != kind:
                continue
            if pattern is None or pattern.lower() in (t["name"] or "").lower():
                out.append(t)
        return out

    def dump_struct(self, t, maxmem=200):
        lines = ["%s %s (size=0x%x / %d bytes)" % (
            "struct" if t["kind"] == 4 else "union", t["name"], t["size"], t["size"])]
        for m in t["members"][:maxmem]:
            lines.append("  +0x%03x  %-38s %s" % (m["bitoff"] // 8, m["name"],
                                                  self.type_str(m["type"])))
        return "\n".join(lines)
