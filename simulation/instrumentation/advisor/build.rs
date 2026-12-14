//! Generate the Rust / native ABI from a single schema. The retail engine
//! and tests still build without the optional Windows and CUDA back ends.
use std::{
    env, fs,
    path::{Path, PathBuf},
    process::Command,
};

fn generate(out: &Path) {
    let mut cpp=String::from("#pragma once\n#include <cstdint>\nusing i32=int32_t; using u32=uint32_t; using f32=float; using f64=double;\n");
    let mut rs = String::from("pub(crate) const MAX_LAYOUTS:usize=32;\n");
    cpp.push_str("constexpr int MAX_LAYOUTS=32;\n");
    let mut in_struct = false;
    for line in include_str!("state.schema")
        .lines()
        .filter(|s| !s.trim().is_empty() && !s.trim_start().starts_with('#'))
    {
        if !line.starts_with(' ') {
            if in_struct {
                cpp.push_str("};\n");
                rs.push_str("}\n");
            }
            cpp.push_str(&format!("struct {line} {{\n"));
            rs.push_str(&format!(
                "#[repr(C)]\n#[derive(Clone, Copy)]\npub(crate) struct {line} {{\n"
            ));
            in_struct = true;
            continue;
        }
        let mut fields = line.split_whitespace();
        let ty = fields.next().unwrap();
        for field in fields {
            let mut parts = field.split(':');
            let name = parts.next().unwrap();
            let mut typ = ty.to_string();
            cpp.push_str(&format!("    {ty} {name}"));
            for n in parts.clone() {
                cpp.push_str(&format!("[{n}]"));
            }
            cpp.push_str(";\n");
            for n in parts.rev() {
                typ = format!("[{typ};{n}]");
            }
            rs.push_str(&format!("    pub {name}: {typ},\n"));
        }
    }
    cpp.push_str("};\n");
    rs.push_str("}\n");
    for (name, size) in [("Start", 54848), ("Track", 130424), ("Outcome", 564)] {
        cpp.push_str(&format!("static_assert(sizeof({name}) == {size});\n"));
        rs.push_str(&format!("#[cfg(target_arch=\"x86_64\")]\nconst _: [(); {size}] = [(); std::mem::size_of::<{name}>()];\n"));
    }
    cpp.push_str("enum Predicate {\n");
    rs.push_str("pub(crate) fn predicate_id(name: &str) -> i32 {\n match name {\n");
    for line in include_str!("predicates.txt").lines() {
        let Some((number, name)) = line.split_once(' ') else {
            continue;
        };
        cpp.push_str(&format!("    P_{name} = {number},\n"));
        rs.push_str(&format!("    \"{name}\" => {number},\n"));
    }
    cpp.push_str("};\n");
    rs.push_str("    _ => -1,\n }\n}\n");
    fs::write(out.join("state.h"), cpp).unwrap();
    fs::write(out.join("state.rs"), rs).unwrap();
}

fn nvcc() -> Option<PathBuf> {
    let root = env::var_os("CUDA_PATH")
        .map(PathBuf::from)
        .map(|p| p.join("bin"));
    root.into_iter()
        .chain(env::split_paths(&env::var_os("PATH")?))
        .map(|p| p.join("nvcc.exe"))
        .find(|p| p.is_absolute() && p.is_file())
}

fn host_compiler(default: &Path) -> PathBuf {
    if let Some(dir) = env::var_os("UMALYTICS_CUDA_CCBIN") {
        return dir.into();
    }
    // Older toolkits reject recent Visual Studio 2022 front ends.
    if let Some(dir) = env::var_os("ProgramFiles(x86)") {
        let tools =
            PathBuf::from(dir).join("Microsoft Visual Studio/2019/BuildTools/VC/Tools/MSVC");
        if let Ok(list) = fs::read_dir(tools) {
            if let Some(dir) = list
                .flatten()
                .map(|e| e.path().join("bin/Hostx64/x64"))
                .filter(|p| p.join("cl.exe").exists())
                .max()
            {
                return dir;
            }
        }
    }
    default.to_path_buf()
}

fn main() {
    println!("cargo:rustc-check-cfg=cfg(advisor_native)");
    println!("cargo:rustc-check-cfg=cfg(advisor_cuda)");
    println!("cargo:rerun-if-changed=src/advisor");
    let out = PathBuf::from(env::var_os("OUT_DIR").unwrap());
    generate(&out);
    for key in [
        "UMALYTICS_NATIVE",
        "UMALYTICS_CUDA",
        "CUDA_PATH",
        "UMALYTICS_CUDA_CCBIN",
        "PATH",
    ] {
        println!("cargo:rerun-if-env-changed={key}");
    }
    if env::var("TARGET").unwrap() != "x86_64-pc-windows-msvc"
        || env::var("HOST") != env::var("TARGET")
        || env::var("UMALYTICS_NATIVE").as_deref() == Ok("0")
    {
        return;
    }
    let mut native = cc::Build::new();
    native
        .cpp(true)
        .include(&out)
        .opt_level(2)
        .flag("/Ob3")
        .flag("/arch:AVX2")
        // MSVC 2022 defaults to separate operations under /fp:precise.
        // checkout.cpp selects strict semantics on older compilers.
        .flag("/fp:precise")
        .flag("/std:c++17")
        .flag("/EHsc")
        .file("src/advisor/checkout.cpp");
    if let Err(error) = native.try_compile("checkout") {
        if env::var("UMALYTICS_NATIVE").as_deref() == Ok("1") {
            panic!("Required CPU evaluator failed: {error}");
        }
        println!("cargo:warning=Native Advisor unavailable ({error}), using Rust.");
        return;
    }
    println!("cargo:rustc-cfg=advisor_native");
    let mode = env::var("UMALYTICS_CUDA").unwrap_or_default();
    if mode == "0" {
        return;
    }
    let Some(compiler) = nvcc() else {
        assert!(mode != "1", "UMALYTICS_CUDA=1 requires nvcc.exe");
        return;
    };
    let cl = native.get_compiler();
    let default = cl.path().parent().unwrap();
    let bin = if compiler.to_string_lossy().contains("v11.")
        || env::var_os("UMALYTICS_CUDA_CCBIN").is_some()
    {
        host_compiler(default)
    } else {
        default.to_path_buf()
    };
    // Disable contraction on both targets. Small differences in lane and
    // activation thresholds can otherwise change subsequent random draws.
    let result = Command::new(compiler)
        .args([
            "-O3",
            "--fmad=false",
            "--std=c++17",
            "-gencode=arch=compute_86,code=[sm_86,compute_86]",
            "-Xcompiler",
            "/fp:strict",
            "-ccbin",
        ])
        .arg(bin)
        .arg("-I")
        .arg(&out)
        .args(["--fatbin", "src/advisor/launch.cu", "-o"])
        .arg(out.join("launch.fatbin"))
        .output();
    match result {
        Ok(r) if r.status.success() => println!("cargo:rustc-cfg=advisor_cuda"),
        r => {
            if mode == "1" {
                panic!("Required CUDA evaluator failed: {r:?}");
            }
            println!("cargo:warning=CUDA build failed, using the CPU. Set UMALYTICS_CUDA=1 for diagnostics.");
        }
    }
}
