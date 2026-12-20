#!/usr/bin/env python3
"""会議室の換気ケースを作る（OpenFOAM v2412, buoyantSimpleFoam 定常）
使い方: python3 make_case.py <ケース名> <作業フォルダ>
部屋 6m(x) x 4m(y) x 2.6m(z)、0.1m の格子。8人（顕熱60W/人、CO2 20L/h/人）、外気 240 m3/h（30 m3/h/人）。
"""
import sys, os, json

L, W, H = 6.0, 4.0, 2.6
DX = 0.1
Q = 240.0 / 3600.0            # m3/s
CO2_PER = 0.020 / 3600.0      # m3/s/人
NPER = 8
RHO = 1.17                    # 吹出し空気の密度の目安（CO2の発生量の重み）
PERSON_W = 60.0               # 顕熱 W/人
PERSON_AREA = 2 * (0.4 + 0.3) * 1.2 + 0.4 * 0.3   # 側面+頭の面 = 1.80 m2

# 着席した人：幅0.4(x) 奥行0.3(y) 高さ1.2m の箱。テーブルの両側に4人ずつ（テーブル自体は省略）
XS = [(1.6, 2.0), (2.4, 2.8), (3.2, 3.6), (4.0, 4.4)]
PEOPLE = [(x0, 0.8, 0.0, x1, 1.1, 1.2) for x0, x1 in XS] + [(x0, 2.9, 0.0, x1, 3.2, 1.2) for x0, x1 in XS]
# 口（CO2の発生）：顔の前の 0.2x0.1x0.1m、床上1.1〜1.2m
MOUTHS = [(x0 + 0.1, 1.1, 1.1, x1 - 0.1, 1.2, 1.2) for x0, x1 in XS] + [(x0 + 0.1, 2.8, 1.1, x1 - 0.1, 2.9, 1.2) for x0, x1 in XS]

def ceil_box(xc, yc, s=0.4):
    h = s / 2
    return (xc - h, yc - h, H - 0.01, xc + h, yc + h, H + 0.01)

CASES = {
    # 冷房（夏）。外壁・窓の熱は省略（全部の壁で熱の出入りなし）
    "A_far":  dict(season="cool", Ts=20.0, supply=("ceil", 1.0, 2.0), exhaust=("ceil", 5.0, 2.0),
                   label="天井給気＋天井排気（離す）"),
    "B_near": dict(season="cool", Ts=20.0, supply=("ceil", 1.0, 2.0), exhaust=("ceil", 2.0, 2.0),
                   label="天井給気＋天井排気（近い）"),
    "D_disp": dict(season="cool", Ts=20.0, supply=("low", 6.0), exhaust=("ceil", 1.0, 2.0),
                   label="床置きの低速給気（置換換気）＋天井排気"),
    # 暖房（冬）。x=0 の面が外壁で、窓 3.6x1.8m（単板 U=6.0）、外気0℃
    "C_heat": dict(season="heat", Ts=None, supply=("ceil", 1.0, 2.0), exhaust=("ceil", 5.0, 2.0),
                   label="暖房：天井給気＋天井排気"),
    "E_heatlow": dict(season="heat", Ts=None, supply=("ceil", 1.0, 2.0), exhaust=("lowx", 6.0),
                   label="暖房：天井給気＋床近くの排気"),
}

HDR = "FoamFile { version 2.0; format ascii; class %s; object %s; }\n"

def w(path, txt):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(txt)

def box(b):
    return "(%g %g %g) (%g %g %g)" % b

def main():
    name, work = sys.argv[1], sys.argv[2]
    c = CASES[name]
    heat = c["season"] == "heat"
    Ts = float(os.environ.get("TS", c["Ts"] if c["Ts"] is not None else 27.0))
    rad = os.environ.get("RAD", "1" if heat else "0") == "1"
    os.makedirs(work, exist_ok=True)
    nx, ny, nz = round(L / DX), round(W / DX), round(H / DX)
    w(f"{work}/system/blockMeshDict", HDR % ("dictionary", "blockMeshDict") + f"""
scale 1;
vertices ((0 0 0) ({L} 0 0) ({L} {W} 0) (0 {W} 0) (0 0 {H}) ({L} 0 {H}) ({L} {W} {H}) (0 {W} {H}));
blocks (hex (0 1 2 3 4 5 6 7) ({nx} {ny} {nz}) simpleGrading (1 1 1));
boundary ( walls {{ type wall; faces ((0 3 2 1) (4 5 6 7) (0 1 5 4) (2 3 7 6) (0 4 7 3) (1 2 6 5)); }} );
""")
    # 人の箱を抜く
    w(f"{work}/system/topoSetDict.people", HDR % ("dictionary", "topoSetDict") + """
actions
(
    { name keep; type cellSet; action new; source boxToCell; boxes (%s); }
    { name keep; type cellSet; action invert; }
);
""" % " ".join(box(b) for b in PEOPLE))

    # 開口の面を選ぶ
    acts = []
    def faceset(nm, b):
        acts.append(f"{{ name {nm}; type faceSet; action new; source patchToFace; patch walls; }}")
        acts.append(f"{{ name {nm}; type faceSet; action subset; source boxToFace; box {box(b)}; }}")
    sup = c["supply"]
    if sup[0] == "ceil":
        faceset("supply", ceil_box(sup[1], sup[2]))
    else:  # 床置きの給気口（x=6 の壁、幅0.8 高さ0.4）
        faceset("supply", (L - 0.01, 1.6, -0.01, L + 0.01, 2.4, 0.41))
    ex = c["exhaust"]
    if ex[0] == "ceil":
        faceset("exhaust", ceil_box(ex[1], ex[2]))
    else:  # 床近くの吸込口（x=6 の壁、幅0.8、床上0.1〜0.4）
        faceset("exhaust", (L - 0.01, 1.6, 0.09, L + 0.01, 2.4, 0.41))
    if heat:
        winbox = (-0.01, 0.2, 0.59, 0.01, 3.8, 2.41)
        faceset("window", winbox)
        faceset("extWall", (-0.01, -0.01, -0.01, 0.01, W + 0.01, H + 0.01))
        acts.append(f"{{ name extWall; type faceSet; action subtract; source boxToFace; box {box(winbox)}; }}")
    acts.append("{ name mouths; type cellSet; action new; source boxToCell; boxes (%s); }"
                % " ".join(box(b) for b in MOUTHS))
    acts.append("{ name mouths; type cellZoneSet; action new; source setToCellZone; set mouths; }")
    w(f"{work}/system/topoSetDict", HDR % ("dictionary", "topoSetDict") + "actions\n(\n    " + "\n    ".join(acts) + "\n);\n")

    pats = ["supply", "exhaust"] + (["window", "extWall"] if heat else [])
    cp = []
    cp.append("{ name person; patchInfo { type wall; } constructFrom patches; patches (oldInternalFaces); }")
    for p in pats:
        typ = "wall" if p in ("window", "extWall") else "patch"
        cp.append(f"{{ name {p}; patchInfo {{ type {typ}; }} constructFrom set; set {p}; }}")
    w(f"{work}/system/createPatchDict", HDR % ("dictionary", "createPatchDict") +
      "pointSync false;\npatches\n(\n    " + "\n    ".join(cp) + "\n);\n")

    nproc = int(os.environ.get("NP", 4))
    w(f"{work}/system/decomposeParDict", HDR % ("dictionary", "decomposeParDict") +
      f"numberOfSubdomains {nproc};\nmethod scotch;\n")

    iters = int(os.environ.get("ITERS", 4000))
    mouthvol = NPER * 0.2 * 0.1 * 0.1
    # CO2の発生 [kg/m3 * m3/s * ppm]。給気の密度をかけておくと、排気のCO2差がちょうど 発生量/給気量 になる
    rho_s = 1e5 / (287.05 * (Ts + 273.15))
    co2_src = rho_s * CO2_PER * NPER * 1e6
    walls_all = "walls|person" + ("|window|extWall" if heat else "")
    w(f"{work}/system/controlDict", HDR % ("dictionary", "controlDict") + f"""
// 定常計算（SIMPLE）。最後に空気齢（age）を流れ場から計算し、CO2は毎回の反復で一緒に解く
application     buoyantSimpleFoam;
startFrom       latestTime;
startTime       0;
stopAt          endTime;
endTime         {iters};
deltaT          1;
writeControl    timeStep;
writeInterval   {iters};
purgeWrite      0;
writeFormat     ascii;
writePrecision  7;
writeCompression off;
timeFormat      general;
timePrecision   6;
runTimeModifiable true;
functions
{{
    // 在室者の呼気のCO2（外気との差、ppm）。発生 {NPER}人 x 20 L/h
    co2
    {{
        type            scalarTransport;
        libs            (solverFunctionObjects);
        field           co2;
        schemesField    co2;
        alphaD          1;
        alphaDt         1.43;   // 乱流シュミット数 0.7
        nCorr           1;
        resetOnStartUp  false;
        writeControl    writeTime;
        fvOptions
        {{
            breath
            {{
                type            scalarSemiImplicitSource;
                selectionMode   cellZone;
                cellZone        mouths;
                volumeMode      absolute;
                sources {{ co2 {{ explicit {co2_src:.4f}; implicit 0; }} }}
            }}
        }}
    }}
    // 空気齢（給気口から入った空気がその場所に届くまでの平均時間、秒）
    age
    {{
        type            age;
        libs            (fieldFunctionObjects);
        phi             phi;
        rho             rho;
        schemesField    age;
        tolerance       1e-6;
        nCorr           1000;
        diffusion       on;
        executeControl  writeTime;   // 流れが収束した最後に1回だけ解く
        writeControl    writeTime;
    }}
    exhaust
    {{
        type            surfaceFieldValue;
        libs            (fieldFunctionObjects);
        regionType      patch;
        name            exhaust;
        operation       weightedAverage;
        weightField     phi;
        fields          (T co2 age);
        writeFields     false;
        executeControl  timeStep;
        executeInterval 50;
        writeControl    timeStep;
        writeInterval   50;
    }}
    flow
    {{
        type            surfaceFieldValue;
        libs            (fieldFunctionObjects);
        regionType      patch;
        name            supply;
        operation       sum;
        fields          (phi);
        writeFields     false;
        executeControl  timeStep;
        executeInterval 50;
        writeControl    timeStep;
        writeInterval   50;
    }}
    heatFlux
    {{
        type            wallHeatFlux;
        libs            (fieldFunctionObjects);
        executeControl  writeTime;
        writeControl    writeTime;
    }}
    probes
    {{
        type            probes;
        libs            (sampling);
        fields          (T U co2);
        executeControl  timeStep;
        executeInterval 10;
        writeControl    timeStep;
        writeInterval   10;
        probeLocations  ((3.05 2.05 1.15) (3.05 2.05 2.35) (3.05 2.05 0.15) (1.05 2.05 1.15) (5.05 2.05 1.15));
    }}
}}
""")
    w(f"{work}/system/fvSchemes", HDR % ("dictionary", "fvSchemes") + """
ddtSchemes      { default steadyState; }
gradSchemes     { default Gauss linear; }
divSchemes
{
    default         none;
    div(phi,U)      bounded Gauss linearUpwind grad(U);
    div(phi,h)      bounded Gauss linearUpwind grad(h);
    div(phi,K)      bounded Gauss linear;
    div(phi,k)      bounded Gauss upwind;
    div(phi,omega)  bounded Gauss upwind;
    div(phi,co2)    bounded Gauss linearUpwind grad(co2);
    div(phi,age)    bounded Gauss linearUpwind grad(age);
    div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear;
    div(Ji,Ii_h)    bounded Gauss upwind;
}
laplacianSchemes { default Gauss linear corrected; }
interpolationSchemes { default linear; }
snGradSchemes   { default corrected; }
wallDist        { method meshWave; }
""")
    w(f"{work}/system/fvSolution", HDR % ("dictionary", "fvSolution") + """
solvers
{
    "rho.*" { solver diagonal; }
    p_rgh { solver GAMG; smoother DIC; tolerance 1e-7; relTol 0.01; }
    "(U|h|k|omega)" { solver PBiCGStab; preconditioner DILU; tolerance 1e-8; relTol 0.1; }
    "(co2|age)" { solver PBiCGStab; preconditioner DILU; tolerance 1e-9; relTol 0; }
    "Ii.*" { solver GAMG; smoother symGaussSeidel; tolerance 1e-4; relTol 0; maxIter 5; nPostSweeps 1; }
}
SIMPLE
{
    momentumPredictor yes;
    nNonOrthogonalCorrectors 0;
}
relaxationFactors
{
    fields { p_rgh 0.7; rho 1; }
    equations { U 0.3; h 0.2; k 0.5; omega 0.5; co2 1; age 1; }
}
""")
    w(f"{work}/constant/g", HDR % ("uniformDimensionedVectorField", "g") +
      "dimensions [0 1 -2 0 0 0 0];\nvalue (0 0 -9.81);\n")
    w(f"{work}/constant/thermophysicalProperties", HDR % ("dictionary", "thermophysicalProperties") + """
thermoType { type heRhoThermo; mixture pureMixture; transport const; thermo hConst; equationOfState perfectGas; specie specie; energy sensibleEnthalpy; }
mixture { specie { molWeight 28.96; } thermodynamics { Cp 1004.4; Hf 0; } transport { mu 1.81e-05; Pr 0.71; } }
""")
    w(f"{work}/constant/turbulenceProperties", HDR % ("dictionary", "turbulenceProperties") +
      "simulationType RAS;\nRAS { RASModel kOmegaSST; turbulence on; printCoeffs on; }\n")
    if rad:
        # 放射は、流れがある程度できてから（500回目から）入れる。最初は off（run_case.sh が切り替える）
        w(f"{work}/constant/radiationProperties", HDR % ("dictionary", "radiationProperties") + "radiation off;\nradiationModel none;\n")
        w(f"{work}/constant/radiationProperties.on", HDR % ("dictionary", "radiationProperties") + """
radiation on;
radiationModel fvDOM;
fvDOMCoeffs { nPhi 2; nTheta 2; tolerance 1e-3; maxIter 5; }
solverFreq 10;
absorptionEmissionModel none;
scatterModel none;
sootModel none;
""")
        w(f"{work}/constant/boundaryRadiationProperties", HDR % ("dictionary", "boundaryRadiationProperties") + """
".*" { type opaqueDiffusive; wallAbsorptionEmissionModel { type multiBandAbsorption; absorptivity (0.9); emissivity (0.9); } }
window { type opaqueDiffusive; wallAbsorptionEmissionModel { type multiBandAbsorption; absorptivity (0.84); emissivity (0.84); } }
""")
    else:
        w(f"{work}/constant/radiationProperties", HDR % ("dictionary", "radiationProperties") + "radiation off;\nradiationModel none;\n")

    T0 = 299.15 if not heat else 295.15
    qr = "none"   # 放射ありのケースは、500回目から run_case.sh が qr に切り替える
    wallT = f"type externalWallHeatFluxTemperature; mode flux; q constant 0; kappaMethod fluidThermo; qr {qr}; relaxation 0.5; value uniform {T0};"
    personT = f"type externalWallHeatFluxTemperature; mode flux; q constant {PERSON_W / PERSON_AREA:.2f}; kappaMethod fluidThermo; qr {qr}; relaxation 0.5; value uniform {T0 + 3};"
    Tbc = [f"walls {{ {wallT} }}", f"person {{ {personT} }}",
           f"supply {{ type fixedValue; value uniform {Ts + 273.15}; }}",
           f"exhaust {{ type inletOutlet; inletValue uniform {T0}; value uniform {T0}; }}"]
    if heat:
        # 外気0℃、熱貫流率から室内側の表面熱伝達抵抗 0.11 を引いた残りを外側の等価な熱伝達率にする（前回と同じ）
        Tbc.append(f"window {{ type externalWallHeatFluxTemperature; mode coefficient; Ta table ((0 295.15) (300 273.15)); h constant 17.6; kappaMethod fluidThermo; qr {qr}; relaxation 0.5; value uniform 285.15; }}")
        Tbc.append(f"extWall {{ type externalWallHeatFluxTemperature; mode coefficient; Ta table ((0 295.15) (300 273.15)); h constant 0.529; kappaMethod fluidThermo; qr {qr}; relaxation 0.5; value uniform 293.15; }}")
    def field(cls, obj, dims, internal, bcs):
        return HDR % (cls, obj) + f"dimensions {dims};\ninternalField {internal};\nboundaryField\n{{\n    " + "\n    ".join(bcs) + "\n}\n"
    w(f"{work}/0.orig/T", field("volScalarField", "T", "[0 0 0 1 0 0 0]", f"uniform {T0}", Tbc))
    wl = f'"({walls_all})"'
    if sup[0] == "ceil":
        supU = "supply { type fixedValue; value SUPPLY_U_LIST; }"   # 面ごとの向きは後で入れる
    else:
        supU = f"supply {{ type flowRateInletVelocity; volumetricFlowRate constant {Q:.6f}; value uniform (0 0 0); }}"
    w(f"{work}/0.orig/U", field("volVectorField", "U", "[0 1 -1 0 0 0 0]", "uniform (0 0 0)",
      [f"{wl} {{ type noSlip; }}", supU,
       "exhaust { type inletOutlet; inletValue uniform (0 0 0); value uniform (0 0 0); }"]))
    w(f"{work}/0.orig/p", field("volScalarField", "p", "[1 -1 -2 0 0 0 0]", "uniform 1e5",
      ['".*" { type calculated; value uniform 1e5; }']))
    w(f"{work}/0.orig/p_rgh", field("volScalarField", "p_rgh", "[1 -1 -2 0 0 0 0]", "uniform 1e5",
      [f"{wl} {{ type fixedFluxPressure; value uniform 1e5; }}", "supply { type fixedFluxPressure; value uniform 1e5; }",
       "exhaust { type prghPressure; p uniform 1e5; value uniform 1e5; }"]))
    w(f"{work}/0.orig/k", field("volScalarField", "k", "[0 2 -2 0 0 0 0]", "uniform 1e-4",
      [f"{wl} {{ type kqRWallFunction; value uniform 1e-4; }}",
       "supply { type turbulentIntensityKineticEnergyInlet; intensity 0.1; value uniform 1e-3; }",
       "exhaust { type inletOutlet; inletValue uniform 1e-4; value uniform 1e-4; }"]))
    w(f"{work}/0.orig/omega", field("volScalarField", "omega", "[0 0 -1 0 0 0 0]", "uniform 0.1",
      [f"{wl} {{ type omegaWallFunction; value uniform 0.1; }}",
       "supply { type turbulentMixingLengthFrequencyInlet; mixingLength 0.02; value uniform 1; }",
       "exhaust { type inletOutlet; inletValue uniform 0.1; value uniform 0.1; }"]))
    w(f"{work}/0.orig/nut", field("volScalarField", "nut", "[0 2 -1 0 0 0 0]", "uniform 0",
      [f"{wl} {{ type nutkWallFunction; value uniform 0; }}", '"(supply|exhaust)" { type calculated; value uniform 0; }']))
    w(f"{work}/0.orig/alphat", field("volScalarField", "alphat", "[1 -1 -1 0 0 0 0]", "uniform 0",
      [f"{wl} {{ type compressible::alphatWallFunction; Prt 0.85; value uniform 0; }}", '"(supply|exhaust)" { type calculated; value uniform 0; }']))
    w(f"{work}/0.orig/co2", field("volScalarField", "co2", "[0 0 0 0 0 0 0]", "uniform 0",
      [f"{wl} {{ type zeroGradient; }}", "supply { type fixedValue; value uniform 0; }",
       "exhaust { type inletOutlet; inletValue uniform 0; value uniform 0; }"]))
    if rad:
        w(f"{work}/0.orig/IDefault", field("volScalarField", "IDefault", "[1 0 -3 0 0 0 0]", "uniform 133.6",
          ['".*" { type greyDiffusiveRadiation; value uniform 133.6; }']))
        w(f"{work}/0.orig/qr", field("volScalarField", "qr", "[1 0 -3 0 0 0 0]", "uniform 0",
          ['".*" { type calculated; value uniform 0; }']))
    meta = dict(name=name, label=c["label"], season=c["season"], Ts=Ts, Q=Q, co2_gen_m3s=CO2_PER * NPER,
                supply=c["supply"], exhaust=c["exhaust"], people=PEOPLE, mouths=MOUTHS, rad=rad,
                room=[L, W, H], co2_src=co2_src)
    json.dump(meta, open(f"{work}/case.json", "w"), ensure_ascii=False, indent=1)

if __name__ == "__main__":
    main()
