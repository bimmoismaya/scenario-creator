#!/usr/bin/env python3
"""
Cek hasil Generate (spec JSON) tanpa model: duplikat, kelengkapan terhadap inventaris elemen,
mutu penulisan. Kesesuaian dengan FSD diperiksa oleh mode Cek Scenario (Claude) dengan laporan ini sebagai dasar.

    python check_scenario.py spec.json            # cetak laporan Markdown
    python check_scenario.py spec.json -o out.md
"""
import argparse
import importlib.util
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
_sp = importlib.util.spec_from_file_location("build_scenario", os.path.join(HERE, "build_scenario.py"))
build = importlib.util.module_from_spec(_sp)
_sp.loader.exec_module(build)

HIGH, MID, LOW = "Tinggi", "Sedang", "Rendah"


def _norm(s):
    return re.sub(r"\W+", " ", str(s).lower()).strip()


def check_spec(spec):
    """Kembalikan {"total": n, "issues": [{"level","kind","where","detail"}]}."""
    issues = []

    def add(level, kind, where, detail):
        issues.append({"level": level, "kind": kind, "where": where, "detail": detail})

    errors, warns, total = build.validate(spec)
    for e in errors:
        add(HIGH, "Spec tidak valid", "", e)
    for w in warns:
        add(LOW if not w.startswith("[Mutu]") else MID, "Mutu", "", w.replace("[Mutu] ", ""))

    cases = [c for s in spec.get("sections", []) if isinstance(s, dict) for c in s.get("cases", []) if isinstance(c, dict)]
    by_desc = {}
    for c in cases:
        by_desc.setdefault(str(c.get("desc") or ""), []).append(c)

    seen = {}
    for c in cases:
        key = (_norm(build._text(c.get("steps"))), _norm(build._text(c.get("expected"))))
        d = str(c.get("desc") or "")
        if key in seen and seen[key] != d:
            add(MID, "Duplikat isi", d[:80], f"Langkah dan hasil sama dengan case '{seen[key][:80]}'")
        seen.setdefault(key, d)
    near = {}
    for d in by_desc:
        near.setdefault(_norm(d), []).append(d)
    for ds in near.values():
        if len(ds) > 1:
            add(MID, "Duplikat deskripsi", ds[0][:80], "Deskripsi hanya berbeda tanda baca atau huruf besar-kecil")

    inv = spec.get("inventory")
    if not isinstance(inv, list) or not inv:
        add(MID, "Inventaris", "", "Tidak ada inventaris elemen di spec; kelengkapan tidak bisa diperiksa otomatis")
        inv = []
    for it in inv:
        if not isinstance(it, dict):
            continue
        name = str(it.get("element") or "(tanpa nama)")
        refs = [str(r) for r in it.get("cases") or []]
        found = [c for r in refs for c in by_desc.get(r, [])]
        missing = [r for r in refs if r not in by_desc]
        reason = str(it.get("reason") or "").strip()
        if missing:
            add(MID, "Referensi case", name, "Case tidak ditemukan di spec: " + "; ".join(m[:60] for m in missing))
        if not found:
            add(HIGH, "Elemen tanpa case", name, "Elemen inventaris tidak punya case" + (f" (alasan: {reason})" if reason else ""))
        elif not reason:
            kinds = {c.get("type") for c in found}
            for need in ("Positive", "Negative"):
                if need not in kinds:
                    add(MID, "Kelengkapan", name, f"Tidak ada case {need} dan tidak ada alasan")
    return {"total": total, "issues": issues, "inventory": len(inv)}


def report_md(result, title=""):
    iss = result["issues"]
    out = [f"# Cek Scenario{': ' + title if title else ''}", "",
           f"- Total case: {result['total']}", f"- Elemen inventaris: {result['inventory']}",
           f"- Temuan: {len(iss)} (Tinggi {sum(i['level'] == HIGH for i in iss)}, "
           f"Sedang {sum(i['level'] == MID for i in iss)}, Rendah {sum(i['level'] == LOW for i in iss)})", ""]
    if not iss:
        out.append("Tidak ada temuan dari pemeriksaan otomatis. Ini bukan jaminan cakupan lengkap.")
    for level in (HIGH, MID, LOW):
        rows = [i for i in iss if i["level"] == level]
        if rows:
            out += [f"## Prioritas {level}", ""]
            out += [f"- **{i['kind']}**{' (' + i['where'] + ')' if i['where'] else ''}: {i['detail']}" for i in rows]
            out.append("")
    return "\n".join(out).rstrip() + "\n"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("spec")
    ap.add_argument("-o", "--output")
    a = ap.parse_args()
    try:
        spec = build.load_spec(a.spec)
    except build.SpecError as e:
        print("ERROR:", e)
        sys.exit(1)
    md = report_md(check_spec(spec), str(spec.get("meta", {}).get("feature_title", "")))
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            f.write(md)
    else:
        print(md)


if __name__ == "__main__":
    main()
