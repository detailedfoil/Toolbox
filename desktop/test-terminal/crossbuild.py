"""Linux build using GCC's Microsoft x64 ABI, LLVM's COFF assembler and GNU PE ld."""
import ctypes as C
import ctypes.util
import pathlib
import subprocess as sp
import tempfile
import os
import re
import sys

root = pathlib.Path(__file__).resolve().parent
llvm = C.CDLL(ctypes.util.find_library("LLVM-19"))
ptr, string = C.c_void_p, C.c_char_p

def api(name, result, *args):
    func = getattr(llvm, "LLVM" + name)
    func.restype = result
    func.argtypes = list(args)
    return func

for component in ("TargetInfo", "Target", "TargetMC", "AsmParser", "AsmPrinter"):
    api("InitializeX86" + component, None)()

def assemble(source, dest):
    target, error = ptr(), string()
    triple = b"x86_64-pc-windows-msvc"
    if api("GetTargetFromTriple", C.c_int, string, C.POINTER(ptr), C.POINTER(string))(triple, C.byref(target), C.byref(error)):
        raise RuntimeError(error.value)
    machine = api("CreateTargetMachine", ptr, ptr, string, string, string, C.c_int, C.c_int, C.c_int)(target, triple, b"x86-64", b"", 2, 0, 0)
    module = api("ModuleCreateWithName", ptr, string)(b"clearterm")
    api("SetTarget", None, ptr, string)(module, triple)
    data = source.encode()
    api("SetModuleInlineAsm2", None, ptr, string, C.c_size_t)(module, data, len(data))
    if api("TargetMachineEmitToFile", C.c_int, ptr, ptr, string, C.c_int, C.POINTER(string))(machine, module, os.fsencode(dest), 1, C.byref(error)):
        raise RuntimeError(error.value)

def build(output):
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        asm = sp.check_output(["gcc", "-S", "-O2", "-Wall", "-Wextra", "-Werror", "-Wno-unused-parameter", "-mabi=ms", "-fshort-wchar", "-ffreestanding", "-mno-red-zone", "-maccumulate-outgoing-args", "-fno-stack-protector", "-fno-asynchronous-unwind-tables", "-fno-ident", "-fno-jump-tables", "-fno-tree-switch-conversion", "-fno-tree-loop-distribute-patterns", "-o", "-", str(root / "app.c")], text=True)
        asm = re.sub(r'^\s*\.section\s+\.rodata[^\n]*', '\n.section .rdata,"dr"', asm, flags=re.M)
        asm = re.sub(r'^\s*\.(?:type|size|local|file)\s+[^\n]*|^\s*\.section\s+\.note[^\n]*', '', asm, flags=re.M)
        # Emit local BSS objects with their original byte alignment.
        asm = re.sub(r'\.comm\s+(\S+?),(\d+),(\d+)', lambda m: f'.lcomm {m[1]},{m[2]},{m[3]}', asm)
        assemble(asm, tmp / "app.obj")
        libs = []
        for dll, names in imports().items():
            stub = tmp / (dll + ".obj")
            assemble(".text\n" + "".join(f".globl {n}\n{n}: ret\n" for n in names), stub)
            definition = tmp / (dll + ".def")
            definition.write_text(f"LIBRARY {dll}.dll\nEXPORTS\n" + "\n".join(names))
            lib = tmp / (dll + ".a")
            sp.run(["ld", "-mi386pep", "--dll", "-e", "0", "-o", tmp / (dll + ".dll"), "--out-implib", lib, definition, stub], check=True)
            libs.append(lib)
        sp.run(["ld", "-mi386pep", "--subsystem", "windows:6.0", "--image-base", "0x400000", "--dynamicbase", "--nxcompat", "--no-insert-timestamp", "-s", "-e", "entry", "-o", output, tmp / "app.obj", *libs], check=True)

def imports():
    groups = {}
    for dll, name in re.findall(r'^API\((\w+),[^,]+,\s*(\w+),', (root / "win.h").read_text(), re.M):
        groups.setdefault(dll, []).append(name)
    return groups

if __name__ == "__main__":
    build(pathlib.Path(sys.argv[1]).resolve())
