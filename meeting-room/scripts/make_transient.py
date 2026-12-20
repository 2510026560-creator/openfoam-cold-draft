#!/usr/bin/env python3
"""定常計算の結果（換気が動いている部屋）から、会議の45分を時間を追って計算するケースを作る
使い方: python3 make_transient.py <定常の作業フォルダ> <新しい作業フォルダ>
  END（秒, 既定2700）, SNAP（断面を残す間隔 秒, 既定120）, AVG0（平均を始める時刻 秒, 既定1800）
t=0 で8人が席につき、CO2は外気と同じ（差0）から増えていく。
空気齢 ageT は「給気口で0、部屋の中では1秒に1秒ずつ年を取る」スカラーとして一緒に解く（初期値は公称換気時間）。
"""
import sys, os, re, json, shutil
src, dst = sys.argv[1], sys.argv[2]
END = float(os.environ.get("END", 2700)); SNAP = float(os.environ.get("SNAP", 120)); AVG0 = float(os.environ.get("AVG0", 1800))
ts = [d for d in os.listdir(src) if re.fullmatch(r"[0-9.]+", d) and d != "0"]
last = max(ts, key=float)
if os.path.exists(dst): shutil.rmtree(dst)
os.makedirs(dst)
shutil.copytree(f"{src}/constant", f"{dst}/constant", ignore=shutil.ignore_patterns("*.on"))
shutil.copytree(f"{src}/system", f"{dst}/system")
shutil.copy(f"{src}/case.json", dst)
os.makedirs(f"{dst}/0")
keep = ["U", "T", "p", "p_rgh", "k", "omega", "nut", "alphat", "IDefault", "qr", "co2"]
for f in keep:
    if os.path.exists(f"{src}/{last}/{f}"):
        shutil.copy(f"{src}/{last}/{f}", f"{dst}/0/{f}")
meta = json.load(open(f"{src}/case.json"))
vol = 6 * 4 * 2.6 - 8 * 0.4 * 0.3 * 1.2
tn = vol / meta["Q"]
# CO2 は 0 から（換気された部屋に人が入る）
c = open(f"{dst}/0/co2").read()
c = re.sub(r"internalField\s+nonuniform\s+List<scalar>\s*\n?\d+\s*\(.*?\)\s*;", "internalField uniform 0;", c, flags=re.S)
c = re.sub(r"(exhaust\s*\{[^}]*?value\s+)nonuniform\s+List<scalar>\s*\n?\d+\s*\([^)]*\)", r"\1uniform 0", c, flags=re.S)
open(f"{dst}/0/co2", "w").write(c)
a = c.replace("internalField uniform 0;", f"internalField uniform {tn:.1f};", 1).replace("object co2", "object ageT")
assert f"uniform {tn:.1f}" in a
a = a.replace("supply { type fixedValue; value uniform 0; }", "supply { type fixedValue; value uniform 0; }")
a = re.sub(r"(exhaust\s*\{[^}]*?inletValue\s+uniform\s+)0", r"\g<1>0", a)
open(f"{dst}/0/ageT", "w").write(a)

cd = open(f"{dst}/system/controlDict").read()
cd = cd.replace("application     buoyantSimpleFoam;", "application     buoyantPimpleFoam;")
# CO2 の発生量：給気の密度 x 20 L/h x 8人 x 1e6（排気のCO2差がちょうど 発生量/給気量 になる）
rho_s = 1e5 / (287.05 * (meta["Ts"] + 273.15))
cd = re.sub(r"co2 \{ explicit [0-9.]+;", "co2 { explicit %.4f;" % (rho_s * meta["co2_gen_m3s"] * 1e6), cd)
cd = re.sub(r"endTime\s+[0-9.]+;", f"endTime         {END:g};", cd)
cd = re.sub(r"deltaT\s+[0-9.]+;", "deltaT          0.02;\nadjustTimeStep  yes;\nmaxCo           5;\nmaxDeltaT       0.5;", cd)
cd = re.sub(r"writeControl\s+timeStep;\nwriteInterval\s+[0-9.]+;", f"writeControl    adjustable;\nwriteInterval   900;", cd, count=1)
rho_ref = 1.17
age_fo = f"""
    // 空気齢（時間を追って解く版）。部屋の中の空気は1秒に1秒年を取る：源 = 密度（{rho_ref}で一定とみなす）
    ageT
    {{
        type            scalarTransport;
        libs            (solverFunctionObjects);
        field           ageT;
        schemesField    co2;
        alphaD          1;
        alphaDt         1.43;
        nCorr           1;
        resetOnStartUp  false;
        writeControl    writeTime;
        fvOptions
        {{
            aging
            {{
                type            scalarSemiImplicitSource;
                selectionMode   all;
                volumeMode      specific;
                sources {{ ageT {{ explicit {rho_ref}; implicit 0; }} }}
            }}
        }}
    }}
    // 断面の動き用：{SNAP:g}秒ごとに書き出す
    snap
    {{
        type            writeObjects;
        libs            (utilityFunctionObjects);
        objects         (T U co2 ageT);
        writeControl    adjustableRunTime;
        writeInterval   {SNAP:g};
    }}
    average
    {{
        type            fieldAverage;
        libs            (fieldFunctionObjects);
        timeStart       {AVG0:g};
        writeControl    writeTime;
        fields
        (
            U {{ mean on; prime2Mean off; base time; }}
            T {{ mean on; prime2Mean off; base time; }}
            co2 {{ mean on; prime2Mean off; base time; }}
            ageT {{ mean on; prime2Mean off; base time; }}
        );
    }}
    seats
    {{
        type            probes;
        libs            (sampling);
        fields          (co2 ageT T);
        executeControl  runTime;
        executeInterval 10;
        writeControl    runTime;
        writeInterval   10;
        probeLocations  ({" ".join("(%.2f %.2f 1.15)" % ((b[0]+b[3])/2 + 0.001, (b[4] + 0.151) if b[1] < 2 else (b[1] - 0.149), ) for b in meta["people"])});
    }}
"""
cd = cd.replace("functions\n{\n", "functions\n{\n" + age_fo, 1)
cd = cd.replace("fields          (T co2 age);", "fields          (T co2 ageT);")
cd = re.sub(r"(exhaust\s*\{.*?)executeControl  timeStep;\n\s*executeInterval 50;\n\s*writeControl    timeStep;\n\s*writeInterval   50;",
            r"\1executeControl  runTime;\n        executeInterval 10;\n        writeControl    runTime;\n        writeInterval   10;", cd, flags=re.S)
cd = re.sub(r"(flow\s*\{.*?)executeControl  timeStep;\n\s*executeInterval 50;\n\s*writeControl    timeStep;\n\s*writeInterval   50;",
            r"\1executeControl  runTime;\n        executeInterval 10;\n        writeControl    runTime;\n        writeInterval   10;", cd, flags=re.S)
cd = cd.replace("executeControl  timeStep;\n        executeInterval 10;\n        writeControl    timeStep;\n        writeInterval   10;",
                "executeControl  runTime;\n        executeInterval 5;\n        writeControl    runTime;\n        writeInterval   5;")
open(f"{dst}/system/controlDict", "w").write(cd)

fs = open(f"{dst}/system/fvSchemes").read()
fs = fs.replace("default steadyState;", "default Euler;").replace("bounded Gauss", "Gauss")
fs = fs.replace("div(phi,U)      Gauss linearUpwind grad(U);", "div(phi,U)      Gauss limitedLinear 0.2;")
fs = fs.replace("div(phi,h)      Gauss linearUpwind grad(h);", "div(phi,h)      Gauss limitedLinear 0.2;")
fs = fs.replace("div(phi,k)      Gauss upwind;", "div(phi,k)      Gauss limitedLinear 0.2;").replace("div(phi,omega)  Gauss upwind;", "div(phi,omega)  Gauss limitedLinear 0.2;")
fs = fs.replace("div(phi,co2)    Gauss linearUpwind grad(co2);", "div(phi,co2)    Gauss limitedLinear01 1;")
fs = fs.replace("div(phi,age)    Gauss linearUpwind grad(age);", "div(phi,age)    bounded Gauss upwind;")
open(f"{dst}/system/fvSchemes", "w").write(fs)
fv = """FoamFile { version 2.0; format ascii; class dictionary; object fvSolution; }
solvers
{
    "rho.*" { solver diagonal; }
    p_rgh { solver GAMG; smoother DIC; tolerance 1e-7; relTol 0.01; }
    p_rghFinal { $p_rgh; relTol 0; }
    "(U|h|k|omega)" { solver PBiCGStab; preconditioner DILU; tolerance 1e-7; relTol 0.1; }
    "(U|h|k|omega)Final" { $U; relTol 0; }
    "(co2|ageT|age)" { solver PBiCGStab; preconditioner DILU; tolerance 1e-9; relTol 0; }
    "Ii.*" { solver GAMG; smoother symGaussSeidel; tolerance 1e-4; relTol 0; maxIter 5; nPostSweeps 1; }
}
PIMPLE { momentumPredictor yes; nOuterCorrectors 1; nCorrectors 2; nNonOrthogonalCorrectors 0; }
relaxationFactors { equations { ".*" 1; } }
"""
open(f"{dst}/system/fvSolution", "w").write(fv)
# 放射は10ステップごと
rp = f"{dst}/constant/radiationProperties"
if os.path.exists(rp):
    open(rp, "w").write(open(rp).read().replace("solverFreq 10;", "solverFreq 20;"))
json.dump(dict(tn=tn, END=END, SNAP=SNAP, AVG0=AVG0, from_steady=f"{src}@{last}"), open(f"{dst}/transient.json", "w"))
print("from", last, "tn", round(tn, 1))
