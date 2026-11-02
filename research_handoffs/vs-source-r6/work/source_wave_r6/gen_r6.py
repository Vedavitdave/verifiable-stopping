"""Source wave r6 (2026-10-28): eight new combinational tasks (four single-file, four via support_files/v1).

Reference models are transcribed from the pinned SOURCE files; description models are written from the
DESCRIPTION TEXT only; every validation control is a Verilog text plus a Python model of that same text.
All controls below were fixed before any checker or simulator was run (none is available here).

Modes:
  python3 gen_r6.py            model checks only (needs nothing but Python)
  python3 gen_r6.py --repo     also pin sources, write the r6 registry, offline screen, specs and packages
Everything is written to new paths only; an existing file with different content stops the run.
"""
import json, os, pathlib, random, sys

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parents[1]
PIN_ROOT = ROOT / "external_sources" / "source_audit"
CLONES = [pathlib.Path(p) for p in os.environ.get("R6_CLONES", "").split(":") if p] or \
         [pathlib.Path("/home/claude/r6/clones") / d for d in ("s4", "s4b", "s1", "up")]

def mask(n): return (1 << n) - 1
def bit(x, i): return (x >> i) & 1
def bits(x, hi, lo): return (x >> lo) & mask(hi - lo + 1)

C910 = ("T-head-Semi_openc910", "b91c90914c19f114d35c8f6b73408eb241ed847c", "openc910", "https://github.com/T-head-Semi/openc910",
        "Apache-2.0", "per-file Apache-2.0 header (T-Head Semiconductor); repository LICENSE", "family:thead",
        "same vendor as openc906 (b4/b5, at its cap); openc910 is a separate project")
ABR = ("chipsalliance_adams-bridge", "1e4b5f8a82d6552e742bfd00e03af51ad15fb81a", "adams-bridge", "https://github.com/chipsalliance/adams-bridge",
       "Apache-2.0", "per-file SPDX Apache-2.0 header; repository LICENSE", "family:adams-bridge",
       "new source family (CHIPS Alliance Caliptra ML-DSA/ML-KEM accelerator); caliptra-rtl's collected axi_addr task is Gisselquist code, a different family")
HZ3 = ("Wren6991_Hazard3@8af992930f71", "8af992930f71a69b0e06c38734c1094f41a05ca0", "Hazard3", "https://github.com/Wren6991/Hazard3",
       "Apache-2.0", "per-file SPDX Apache-2.0 header; repository LICENSE", "family:wren6991",
       "Hazard3 2/4 (b5 hazard3_onehot_encode)")
CVA5 = ("openhwgroup_cva5", "2acf79fa87a94869eb8650c9b5805f14a7d3d9f8", "cva5", "https://github.com/openhwgroup/cva5",
        "Apache-2.0", "per-file Apache-2.0 header (SFU Reconfigurable Computing Lab); repository LICENSE", "family:cva5-sfu",
        "new source family (CVA5, formerly Taiga, Simon Fraser University)")
UHD = ("EttusResearch_uhd", "d1be63490e3f3df22ff2f4ea1315f9aada468562", "uhd", "https://github.com/EttusResearch/uhd",
       "LGPL-3.0-or-later", "per-file SPDX LGPL-3.0-or-later header (Ettus Research); fpga/usrp3/LICENSE.md: Ettus code under "
       "usrp3 is LGPLv3 (repository LICENSE.md defers to per-file statements)", "family:ettus",
       "new source family; lead from an OpenRTLSet row whose repository is the fork ua1zdc/uhd-owl; the pinned file is the "
       "byte-identical upstream EttusResearch/uhd file")

# task -> (repo tuple, path, top, parameters, support files [(path, role)])
SRC = {
 "c910_fadd_close_s0": (C910, "C910_RTL_FACTORY/gen_rtl/vfalu/rtl/ct_fadd_close_s0_h.v", "ct_fadd_close_s0_h", {}, []),
 "c910_decd_special": (C910, "C910_RTL_FACTORY/gen_rtl/idu/rtl/ct_idu_id_decd_special.v", "ct_idu_id_decd_special", {}, []),
 "abr_barrett": (ABR, "src/barrett_reduction/rtl/barrett_reduction.sv", "barrett_reduction", {"prime": 3329, "REG_SIZE": 12}, []),
 "cva5_fp_special": (CVA5, "core/execution_units/fp_unit/fp_special_case_detection.sv", "fp_special_case_detection",
                     {"FRAC_W": 52, "EXPO_W": 11, "SUBNORMAL": 1}, []),
 "abr_decompress": (ABR, "src/decompress/rtl/decompress.sv", "decompress", {},
                    [("src/abr_top/rtl/abr_params_pkg.sv", "package"), ("src/decompress/rtl/decompress_defines_pkg.sv", "package")]),
 "abr_decompose_r1": (ABR, "src/decompose/rtl/decompose_r1_lut.sv", "decompose_r1_lut", {"REG_SIZE": 23},
                      [("src/abr_top/rtl/abr_params_pkg.sv", "package")]),
 "abr_norm_check": (ABR, "src/norm_check/rtl/norm_check.sv", "norm_check",
                    {"MLDSA_Q": 8380417, "GAMMA1": 524288, "BETA": 120, "GAMMA1_MINUS_BETA": 524168, "GAMMA2_MINUS_BETA": 261768},
                    [("src/norm_check/rtl/norm_check_defines_pkg.sv", "package"), ("src/abr_top/rtl/abr_params_pkg.sv", "package")]),
 "hazard3_shift_barrel": (HZ3, "hdl/arith/hazard3_shift_barrel.v", "hazard3_shift_barrel", {"EXTENSION_ZBB": 0},
                          [("hdl/hazard3_config.vh", "include"), ("hdl/hazard3_width_const.vh", "include")]),
 "uhd_float_to_fixed": (UHD, "fpga/usrp3/lib/vita_200/xxf_to_xxs.v", "xxf_to_xxs", {"FBITS": 32, "QWIDTH": 16}, []),
 "uhd_cic_dec_shifter": (UHD, "fpga/usrp3/lib/dsp/cic_dec_shifter.v", "cic_dec_shifter", {"bw": 16, "maxbitgain": 28}, []),
}
EXTRA_LICENCE_FILES = {"uhd": ["fpga/usrp3/LICENSE.md"]}   # pinned next to the sources as licence evidence
FAMILY_FN = {"c910_fadd_close_s0": "arithmetic+leading-one anticipation", "c910_decd_special": "instruction decoder",
             "abr_barrett": "constant division", "cva5_fp_special": "floating-point classification",
             "abr_decompress": "fixed-point rounding", "abr_decompose_r1": "range binning",
             "abr_norm_check": "range check", "hazard3_shift_barrel": "barrel shifter",
             "uhd_float_to_fixed": "float-to-fixed conversion", "uhd_cic_dec_shifter": "gain normalisation (log-scaled slice)"}

def src_path(tid, path=None):
    """The pinned copy when it exists (after --repo), else the clone directory named in R6_CLONES."""
    repo, p = SRC[tid][0], path or SRC[tid][1]
    pinned = PIN_ROOT / repo[2] / repo[1][:12] / p
    if pinned.is_file():
        return pinned
    for c in CLONES:
        if (c / repo[0] / p).is_file():
            return c / repo[0] / p
    raise FileNotFoundError((tid, p))

IFACE = {
 "c910_fadd_close_s0": [("close_adder0", "input", 11), ("close_adder1", "input", 11), ("close_eq", "output", 1),
                        ("close_op_chg", "output", 1), ("close_sum", "output", 11), ("ff1_pred", "output", 4),
                        ("ff1_pred_onehot", "output", 11)],
 "c910_decd_special": [("cp0_idu_cskyee", "input", 1), ("cp0_idu_frm", "input", 3), ("cp0_idu_fs", "input", 2),
                       ("x_inst", "input", 32), ("x_fence", "output", 1), ("x_fence_type", "output", 3), ("x_split", "output", 1),
                       ("x_split_long_type", "output", 10), ("x_split_potnt", "output", 3), ("x_split_short", "output", 1),
                       ("x_split_short_potnt", "output", 3), ("x_split_short_type", "output", 7)],
 "abr_barrett": [("x", "input", 24), ("inv", "output", 12), ("r", "output", 12)],
 "cva5_fp_special": [("expo", "input", 11), ("frac", "input", 52), ("is_inf", "output", 1), ("is_SNaN", "output", 1),
                     ("is_QNaN", "output", 1), ("is_zero", "output", 1), ("hidden", "output", 1)],
 "abr_decompress": [("op_i", "input", 12), ("mode", "input", 2), ("op_o", "output", 12)],
 "abr_decompose_r1": [("r", "input", 23), ("r1", "output", 4), ("r_corner", "output", 1), ("z_nez", "output", 1)],
 "abr_norm_check": [("enable", "input", 1), ("mode", "input", 2), ("opa_i", "input", 23), ("invalid", "output", 1)],
 "hazard3_shift_barrel": [("din", "input", 32), ("shamt", "input", 5), ("right_nleft", "input", 1), ("rotate", "input", 1),
                          ("arith", "input", 1), ("dout", "output", 32)],
 "uhd_float_to_fixed": [("i_float", "input", 32), ("o_fixed", "output", 16)],
 "uhd_cic_dec_shifter": [("rate", "input", 8), ("signal_in", "input", 44), ("signal_out", "output", 16)],
}

# ============================================================== reference models (transcribed from the pinned source)
def ref_close(a, b):                                  # ct_fadd_close_s0_h
    s0 = (a - b) & mask(12); s1 = (b - a) & mask(12)
    total = s1 & mask(11) if bit(s0, 11) else s0 & mask(11)
    chg = bit(s0, 11); eq = int(not bit(s0, 11) and not bit(s1, 11))
    c = ~b & mask(11)
    t = a ^ c; g = a & c; z = ~a & ~c & mask(11)
    f = 0
    f |= ((bit(g, 10) & (1 - bit(z, 9))) | (bit(z, 10) & (1 - bit(g, 9)))) << 10
    f |= ((bit(t, 1) & (bit(g, 0) | bit(z, 0))) | ((1 - bit(t, 1)) & (bit(z, 0) | bit(g, 0))))
    for i in range(1, 10):
        if bit(t, i + 1):
            fi = (bit(g, i) & (1 - bit(z, i - 1))) | (bit(z, i) & (1 - bit(g, i - 1)))
        else:
            fi = (bit(g, i) & (1 - bit(g, i - 1))) | (bit(z, i) & (1 - bit(z, i - 1)))
        f |= fi << i
    oh, pr = 0, 0                                      # casez over f[8:0]; default 0/0
    for k in range(8, -1, -1):
        if bit(f, k):
            oh, pr = 1 << k, 10 - k
            break
    if bit(f, 10) or bit(f, 9):
        oh, pr = (1 << 10, 0) if bit(f, 10) else (1 << 9, 1)
    return (eq, chg, total, pr, oh)

def ref_special(sk, frm, fs, I):                      # ct_idu_id_decd_special
    f = lambda hi, lo: bits(I, hi, lo)
    st0 = int(((f(15, 12) << 7 | f(6, 0)) == 0b1001_0000010 and f(11, 7) != 0) or
              (f(6, 0) == 0b1101111 and f(11, 7) != 0) or
              ((f(14, 12) << 7 | f(6, 0)) == 0b000_1100111 and f(11, 7) != 0))
    k1 = f(31, 27) << 10 | f(24, 22) << 7 | f(6, 0)
    st1 = int(k1 in (0b11000_000_1010011, 0b11010_000_1010011) and fs != 0 and f(14, 12) not in (5, 6)
              and not (f(14, 12) == 7 and frm in (5, 6, 7)))
    k2 = f(31, 27) << 10 | f(14, 12) << 7 | f(6, 0)
    L2 = [(v << 10) | (0b100 << 7) | 0b0001011 for v in (1, 3, 5, 7, 9, 11, 13, 15, 17, 19, 21, 23, 25, 27)] + \
         [(v << 10) | (0b101 << 7) | 0b0001011 for v in (1, 3, 5, 7, 9, 11, 13, 15)]
    st2 = int(sk and k2 in L2)
    L3 = [(0b11100 << 10) | (0b100 << 7) | 0b0001011, (0b11110 << 10) | (0b100 << 7) | 0b0001011,
          (0b11111 << 10) | (0b100 << 7) | 0b0001011, (0b11100 << 10) | (0b101 << 7) | 0b0001011,
          (0b11111 << 10) | (0b101 << 7) | 0b0001011]
    st3 = int(sk and k2 in L3)
    stype = st0 | st1 << 1 | st2 << 2 | st3 << 3
    lt0 = int((f(14, 13) << 7 | f(6, 0)) == 0b01_0101111 and
              ((f(31, 27) << 5 | f(24, 20)) == 0b00010_00000 or
               f(31, 27) in (0b00011, 0b00000, 0b00001, 0b00100, 0b01000, 0b01100, 0b10000, 0b10100, 0b11000, 0b11100)))
    ft0 = int(sk and I in (0x0180000b, 0x0190000b, 0x01a0000b, 0x01b0000b, 0x0010000b, 0x0020000b, 0x0030000b))
    ft1 = int(I in (0x10200073, 0x30200073, 0x10500073) or
              (f(14, 12) << 7 | f(6, 0)) in [(x << 7) | 0b1110011 for x in (1, 2, 3, 5, 6, 7)])
    ft2 = int((f(14, 12) << 7 | f(6, 0)) == 0b001_0001111 or (f(31, 25) << 15 | f(14, 0)) == 0b0001001_000000001110011)
    ftype = ft0 | ft1 << 1 | ft2 << 2
    return (int(ftype != 0), ftype, lt0, lt0, lt0, int(stype != 0), int((stype & 15) != 0), stype)

def ref_barrett(x):                                    # barrett_reduction, prime 3329, REG_SIZE 12
    m = (1 << 24) // 3329
    u = ((x * m) & mask(37)) >> 24
    u &= mask(13)
    up = (u * 3329) & mask(25)
    re = (x - up) & mask(25)
    add = re >= 3329
    r = ((re - 3329) & mask(25)) & mask(12) if add else re & mask(12)
    inv = ((u + 1) & mask(13)) & mask(12) if add else u & mask(12)
    return (inv, r)

def ref_fpspecial(expo, frac):                         # fp_special_case_detection, FRAC_W 52, EXPO_W 11, SUBNORMAL 1
    all1 = int(expo == mask(11)); low0 = int(bits(frac, 50, 0) == 0); hid = int(expo != 0); m = bit(frac, 51)
    return (all1 & (1 - m) & low0, all1 & (1 - m) & (1 - low0), all1 & m, (1 - hid) & (1 - m) & low0, hid)

Q_KEM = 3329
def ref_decompress(op, mode):                          # decompress (MLKEM_Q 3329, width 12)
    d = {0: 1, 1: 5, 2: 11}.get(mode, 1)
    red = op if op < Q_KEM else (op - Q_KEM) & mask(12)
    ma = Q_KEM * op + 2 ** (d - 1)                     # fits in the declared 24 bits
    return (red if mode == 3 else (ma >> d) & mask(12),)

G2 = (8380417 - 1) // 32
def ref_decompose(r):                                  # decompose_r1_lut, REG_SIZE 23, MLDSA_GAMMA2 261888
    for j in range(16):
        if r <= (2 * j + 1) * G2:
            return (j, 0, int(j != 0))
    return (0, 1, 0)

QD = 8380417
def ref_norm(en, mode, opa):                           # norm_check
    bound = {0: 524288 - 120, 1: G2 - 120, 2: G2}.get(mode, 0)
    qmb = (QD - bound) & mask(23)
    return (int(en and opa >= bound and opa <= qmb),)

def ref_shift(din, shamt, rn, rot, ar):                # hazard3_shift_barrel, W_DATA 32, EXTENSION_ZBB 0
    rev = lambda v: int(format(v, "032b")[::-1], 2)
    dr = rev(din) if rn else din
    sext = ar & (dr & 1)
    acc = dr
    for i in range(5):
        if bit(shamt, i):
            k = 1 << i
            acc = ((acc << k) & mask(32)) | ((mask(32) if sext else 0) & ~((mask(32) << k) & mask(32)) & mask(32))
    return (rev(acc) if rn else acc,)

def sext(v, n): return v - (1 << n) if v >> (n - 1) else v
def ref_xxf(f):                                        # xxf_to_xxs, FBITS 32, QWIDTH 16 (MBITS 23, EBITS 8, RADIX 15)
    neg, e, m = bit(f, 31), bits(f, 30, 23), bits(f, 22, 0)
    is_zero = e == 0 and m == 0; is_denorm = e == 0 and m != 0; is_inf = e == 0xFF and m == 0
    sdiff8 = (15 - 23 - 127) & 0xFF                    # SDIFF[EBITS-1:0]
    shift = sext((sext(sdiff8, 8) + sext(e, 8)) & 0xFF, 8)   # 8-bit signed sum, wraps
    amt = (-shift) & 0xFF                              # -shift is 8 bits; a shift amount is unsigned
    sm = (((1 << 23) | m) >> amt) & mask(32)
    if sm > 0x8000 and neg:
        sat = 0x8000
    elif sm > 0x7FFF and not neg:
        sat = 0x7FFF
    else:
        sat = sm & mask(16)
    if is_inf:
        return (0x8000 if neg else 0x7FFF,)
    if is_denorm or is_zero:
        return (0,)
    return (((~sat + 1) & mask(16)) if neg else sat,)

_CIC = None
def cic_table():
    global _CIC
    if _CIC is None:
        import re
        t = src_path("uhd_cic_dec_shifter").read_text()
        body = t.split("function [4:0] bitgain;")[1].split("endfunction")[0]
        _CIC = {}
        for mm in re.finditer(r"((?:8'd\d+\s*,?\s*)+):\s*bitgain\s*=\s*(\d+);", body):
            for r in re.findall(r"8'd(\d+)", mm.group(1)):
                _CIC[int(r)] = int(mm.group(2))
        assert "default : bitgain = 28;" in body and len(_CIC) == 108
    return _CIC
def ref_cic(rate, sig):                                # cic_dec_shifter, bw 16, maxbitgain 28
    g = cic_table().get(rate, 28)
    return ((sig >> g) & mask(16),)                    # every bitgain value has its own slice case

# ============================================================== descriptions
COMB = "It is purely combinational: the outputs depend only on the current inputs. "
D = {}
D["c910_fadd_close_s0"] = (
 "This circuit is the first step of the close path of a half-precision floating-point adder: it subtracts two 11-bit "
 "significands and predicts where the leading 1 of the difference will be. " + COMB +
 "Let a = close_adder0 and b = close_adder1, both unsigned 11-bit numbers; bit 0 is the least significant bit.\n"
 " - close_op_chg is 1 exactly when a < b. close_eq is 1 exactly when a = b.\n"
 " - close_sum is the absolute difference |a - b| (it fits in 11 bits for every input).\n"
 " - Leading-one prediction: let c be the bitwise NOT of b (11 bits). For each bit position i (0 to 10) let "
 "T[i] = a[i] XOR c[i], G[i] = a[i] AND c[i], and Z[i] = (NOT a[i]) AND (NOT c[i]). Form an 11-bit vector F:\n"
 "   F[10] = (G[10] AND NOT Z[9]) OR (Z[10] AND NOT G[9]);\n"
 "   F[0] = G[0] OR Z[0];\n"
 "   for i = 1 to 9: if T[i+1] = 1 then F[i] = (G[i] AND NOT Z[i-1]) OR (Z[i] AND NOT G[i-1]); "
 "otherwise F[i] = (G[i] AND NOT G[i-1]) OR (Z[i] AND NOT Z[i-1]).\n"
 " - If F is all zeros, ff1_pred = 0 and ff1_pred_onehot = 0. Otherwise let k be the position of the most "
 "significant 1 in F; ff1_pred = 10 - k (a 4-bit number) and ff1_pred_onehot has exactly bit k set.")
D["c910_decd_special"] = (
 "This circuit flags RISC-V and vendor-extension instructions that need special handling in a decoder: fences and "
 "instructions that must be split into micro-operations. " + COMB +
 "Write I for x_inst (bit 0 least significant), I[h:l] for a bit field, and give field values in binary. "
 "E = cp0_idu_cskyee enables the vendor extension. A list of field values separated by commas means the "
 "concatenation, most significant field first.\n"
 "x_split_short_type (7 bits):\n"
 " - bit 0 is 1 when any of these holds, each together with I[11:7] not equal to 00000: "
 "{I[15:12], I[6:0]} = 1001, 0000010; or I[6:0] = 1101111; or {I[14:12], I[6:0]} = 000, 1100111.\n"
 " - bit 1 is 1 when {I[31:27], I[24:22], I[6:0]} is 11000, 000, 1010011 or 11010, 000, 1010011, and also "
 "cp0_idu_fs is not 00, and I[14:12] is neither 101 nor 110, and it is not the case that I[14:12] = 111 while "
 "cp0_idu_frm is 101, 110 or 111.\n"
 " - bit 2 is 1 when E = 1, I[6:0] = 0001011, and either I[14:12] = 100 with I[31:27] equal to one of the odd values "
 "1, 3, 5, ..., 27 (decimal), or I[14:12] = 101 with I[31:27] equal to one of the odd values 1, 3, 5, ..., 15.\n"
 " - bit 3 is 1 when E = 1, I[6:0] = 0001011, and either I[14:12] = 100 with I[31:27] equal to 11100, 11110 or "
 "11111, or I[14:12] = 101 with I[31:27] equal to 11100 or 11111.\n"
 " - bits 6 to 4 are 0 for every input.\n"
 "x_split_short is the OR of all bits of x_split_short_type. x_split_short_potnt[0] is the OR of "
 "x_split_short_type bits 3 to 0; x_split_short_potnt bits 2 and 1 are 0 for every input.\n"
 "x_split_long_type (10 bits): bit 0 is 1 when {I[14:13], I[6:0]} = 01, 0101111 and either "
 "{I[31:27], I[24:20]} = 00010, 00000 or I[31:27] is one of 00011, 00000, 00001, 00100, 01000, 01100, 10000, "
 "10100, 11000, 11100; bits 9 to 1 are 0 for every input. x_split equals x_split_long_type bit 0; x_split_potnt[0] equals "
 "it too, and x_split_potnt bits 2 and 1 are 0 for every input.\n"
 "x_fence_type (3 bits):\n"
 " - bit 0 is 1 when E = 1 and I (written in hex) is 0180000B, 0190000B, 01A0000B, 01B0000B, 0010000B, 0020000B "
 "or 0030000B.\n"
 " - bit 1 is 1 when I is 10200073, 30200073 or 10500073 (hex), or when I[6:0] = 1110011 and I[14:12] is 001, 010, "
 "011, 101, 110 or 111.\n"
 " - bit 2 is 1 when {I[14:12], I[6:0]} = 001, 0001111, or when I[31:25] = 0001001 and I[14:0] = "
 "000000001110011.\n"
 "x_fence is the OR of the three bits of x_fence_type.")
D["abr_barrett"] = (
 "This circuit divides a 24-bit unsigned number by the constant 3329 (the ML-KEM modulus). " + COMB +
 "x is an unsigned 24-bit number. r is the remainder of x divided by 3329, so r is between 0 and 3328 inclusive (12 bits). "
 "inv is the quotient floor(x / 3329) reduced modulo 4096, that is, its low 12 bits (the full quotient can be "
 "as large as 5039, in which case the most significant bit is dropped).")
D["cva5_fp_special"] = (
 "This circuit classifies a double-precision floating-point value given as its exponent and fraction fields. "
 + COMB + "expo is the 11-bit biased exponent and frac the 52-bit fraction (frac[51] is its most significant bit); "
 "there is no sign input.\n"
 " - hidden is 1 exactly when expo is not 0.\n"
 " - is_inf is 1 exactly when expo is all ones and frac is 0.\n"
 " - is_QNaN is 1 exactly when expo is all ones and frac[51] = 1.\n"
 " - is_SNaN is 1 exactly when expo is all ones, frac[51] = 0 and frac[50:0] is not 0.\n"
 " - is_zero is 1 exactly when expo is 0 and frac is 0 (a subnormal value, with expo 0 and frac not 0, is not zero).")
D["abr_decompress"] = (
 "This circuit implements the ML-KEM decompression step for one 12-bit coefficient, with modulus q = 3329. "
 + COMB + "op_i is an unsigned 12-bit value and mode selects the operation. For mode 0, 1 and 2 let d be 1, 5 and 11 "
 "respectively; op_o is floor((3329 * op_i + 2^(d-1)) / 2^d) reduced modulo 4096 (its low 12 bits). This uses "
 "op_i exactly as given, even when op_i >= 3329. For mode 3, op_o = op_i when op_i < 3329 and op_o = op_i - 3329 "
 "otherwise.")
D["abr_decompose_r1"] = (
 "This circuit computes the high part of an ML-DSA coefficient decomposition. " + COMB +
 "r is an unsigned 23-bit number and G = 261888 (that is (8380417 - 1) / 32). r1 is the smallest j in 0..15 for "
 "which r is at most (2j + 1) * G; in that case r_corner = 0. If r > 31 * G (no such j exists), r1 = 0 and r_corner = 1. "
 "z_nez is 1 exactly when r1 is not 0.")
D["abr_norm_check"] = (
 "This circuit checks whether a coefficient violates an ML-DSA norm limit. " + COMB +
 "opa_i is an unsigned 23-bit number. mode selects a limit B: mode 0 gives B = 524168 (2^19 - 120), mode 1 gives "
 "B = 261768 (261888 - 120), mode 2 gives B = 261888, and mode 3 gives B = 0. invalid is 1 exactly when enable = 1 "
 "and opa_i is at least B and at most 8380417 - B (both ends included); otherwise invalid is 0.")
D["hazard3_shift_barrel"] = (
 "This circuit is a 32-bit shifter for left shifts, logical right shifts and arithmetic right shifts. " + COMB +
 "din is the 32-bit value and shamt (0 to 31) the number of places; bit 0 is the least significant bit. The input rotate "
 "has no effect.\n"
 " - right_nleft = 0 (shifting left): dout is din shifted left by shamt places, keeping 32 bits. The shamt vacated low "
 "bits are filled with 1 when arith = 1 and din[0] = 1, and with 0 otherwise.\n"
 " - right_nleft = 1 (shifting right): dout is din shifted right by shamt places. The shamt vacated high bits are "
 "filled with 1 when arith = 1 and din[31] = 1, and with 0 otherwise.")

D["uhd_float_to_fixed"] = (
 "This circuit converts an IEEE single-precision floating-point number to a 16-bit two's-complement fixed-point "
 "number with 15 fraction bits (one unit is 2^15, so 0.5 gives 16384; 1.0 and above saturate as described below). " + COMB +
 "Write S = i_float[31] (the sign), E = i_float[30:23] (the biased power-of-two field, 0 to 255) and M = i_float[22:0] (the 23-bit fraction field).\n"
 " - If E = 255 and M = 0 (infinity): o_fixed = 8000 (hex) when S = 1 and 7FFF (hex) when S = 0.\n"
 " - Otherwise, if E = 0 (zero or subnormal): o_fixed = 0.\n"
 " - Otherwise compute an unsigned magnitude V: when E is at most 135, V = floor((2^23 + M) / 2^(135 - E)); when E is at least 136 "
 "(this includes E = 255 with M not 0), V = 0. Note that large values with E from 136 to 254 therefore give 0; "
 "they do not saturate.\n"
 " - When S = 0: o_fixed = 7FFF (hex) if V > 32767, else o_fixed = V.\n"
 " - When S = 1: o_fixed = 8000 (hex) if V > 32768, else o_fixed = the 16-bit two's complement of V, that is "
 "(65536 - V) modulo 65536.")
D["uhd_cic_dec_shifter"] = (
 "This circuit rescales the output of a CIC decimation filter by dropping low-order bits according to the decimation "
 "rate. " + COMB + "rate is an unsigned 8-bit number and signal_in a 44-bit value; bit 0 is the least significant bit. "
 "A gain g is chosen from rate: when rate = 0, g = 28; otherwise g is the smallest non-negative integer such that "
 "rate^4 is at most 2^g, but at most 28 (so rate = 1 gives 0, rate = 2 gives 4, rate = 3 gives 7, rate = 107 gives 27, and "
 "every rate from 108 to 255 gives 28). signal_out is the 16-bit field signal_in[g+15:g], that is "
 "floor(signal_in / 2^g) modulo 65536.")

# ============================================================== description-only models
def dm_close(a, b):
    c = ~b & 2047
    T = [((a >> i) & 1) ^ ((c >> i) & 1) for i in range(11)]
    G = [((a >> i) & 1) & ((c >> i) & 1) for i in range(11)]
    Z = [(1 - ((a >> i) & 1)) & (1 - ((c >> i) & 1)) for i in range(11)]
    F = [0] * 11
    F[10] = (G[10] & (1 - Z[9])) | (Z[10] & (1 - G[9]))
    F[0] = G[0] | Z[0]
    for i in range(1, 10):
        F[i] = ((G[i] & (1 - Z[i - 1])) | (Z[i] & (1 - G[i - 1]))) if T[i + 1] else \
               ((G[i] & (1 - G[i - 1])) | (Z[i] & (1 - Z[i - 1])))
    ks = [i for i in range(11) if F[i]]
    pr, oh = (10 - max(ks), 1 << max(ks)) if ks else (0, 0)
    return (int(a == b), int(a < b), abs(a - b), pr, oh)

def dm_special(E, frm, fs, I):
    fld = lambda h, l: (I >> l) % 2 ** (h - l + 1)
    cat = lambda *ps: int("".join(format(v, f"0{w}b") for v, w in ps), 2)
    rdnz = fld(11, 7) != 0
    b0 = (cat((fld(15, 12), 4), (fld(6, 0), 7)) == 0b10010000010 and rdnz) or (fld(6, 0) == 0b1101111 and rdnz) or \
         (cat((fld(14, 12), 3), (fld(6, 0), 7)) == 0b0001100111 and rdnz)
    k = cat((fld(31, 27), 5), (fld(24, 22), 3), (fld(6, 0), 7))
    b1 = k in (0b110000001010011, 0b110100001010011) and fs != 0 and fld(14, 12) not in (0b101, 0b110) and \
         not (fld(14, 12) == 0b111 and frm in (0b101, 0b110, 0b111))
    b2 = E == 1 and fld(6, 0) == 0b0001011 and ((fld(14, 12) == 0b100 and fld(31, 27) in range(1, 28, 2)) or
                                               (fld(14, 12) == 0b101 and fld(31, 27) in range(1, 16, 2)))
    b3 = E == 1 and fld(6, 0) == 0b0001011 and ((fld(14, 12) == 0b100 and fld(31, 27) in (0b11100, 0b11110, 0b11111)) or
                                               (fld(14, 12) == 0b101 and fld(31, 27) in (0b11100, 0b11111)))
    st = int(b0) + 2 * int(b1) + 4 * int(b2) + 8 * int(b3)
    lt = int(cat((fld(14, 13), 2), (fld(6, 0), 7)) == 0b010101111 and
             (cat((fld(31, 27), 5), (fld(24, 20), 5)) == 0b0001000000 or
              fld(31, 27) in (0b00011, 0b00000, 0b00001, 0b00100, 0b01000, 0b01100, 0b10000, 0b10100, 0b11000, 0b11100)))
    f0 = E == 1 and I in (0x0180000B, 0x0190000B, 0x01A0000B, 0x01B0000B, 0x0010000B, 0x0020000B, 0x0030000B)
    f1 = I in (0x10200073, 0x30200073, 0x10500073) or (fld(6, 0) == 0b1110011 and fld(14, 12) in (1, 2, 3, 5, 6, 7))
    f2 = cat((fld(14, 12), 3), (fld(6, 0), 7)) == 0b0010001111 or (fld(31, 25) == 0b0001001 and fld(14, 0) == 0b000000001110011)
    ft = int(f0) + 2 * int(f1) + 4 * int(f2)
    return (int(ft > 0), ft, lt, lt, lt, int(st > 0), int(st % 16 > 0), st)

def dm_barrett(x): return ((x // 3329) % 4096, x % 3329)

def dm_fpspecial(expo, frac):
    allone = expo == 2047
    return (int(allone and frac == 0), int(allone and frac < 2 ** 51 and frac != 0), int(allone and frac >= 2 ** 51),
            int(expo == 0 and frac == 0), int(expo != 0))

def dm_decompress(op, mode):
    if mode == 3:
        return (op if op < 3329 else op - 3329,)
    d = [1, 5, 11][mode]
    return (((3329 * op + 2 ** (d - 1)) // 2 ** d) % 4096,)

def dm_decompose(r):
    G = 261888
    for j in range(16):
        if r <= (2 * j + 1) * G:
            return (j, 0, int(j != 0))
    return (0, 1, 0)

def dm_norm(en, mode, opa):
    B = [524168, 261768, 261888, 0][mode]
    return (int(en == 1 and B <= opa <= 8380417 - B),)

def dm_shift(din, shamt, rn, rot, ar):
    if rn == 0:
        fill = (2 ** shamt - 1) if (ar == 1 and din % 2 == 1) else 0
        return (((din * 2 ** shamt) % 2 ** 32) + fill,)
    fill = (2 ** 32 - 2 ** (32 - shamt)) if (ar == 1 and din >= 2 ** 31) else 0
    return ((din // 2 ** shamt) + fill,)

def dm_xxf(f):
    S, E, M = f >> 31, (f >> 23) % 256, f % 2 ** 23
    if E == 255 and M == 0:
        return (0x8000 if S else 0x7FFF,)
    if E == 0:
        return (0,)
    V = (2 ** 23 + M) // 2 ** (135 - E) if E <= 135 else 0
    if S == 0:
        return (0x7FFF if V > 32767 else V,)
    return (0x8000 if V > 32768 else (65536 - V) % 65536,)

def dm_cic(rate, sig):
    if rate == 0:
        g = 28
    else:
        g = 0
        while rate ** 4 > 2 ** g:
            g += 1
        g = min(g, 28)
    return ((sig // 2 ** g) % 65536,)

# ============================================================== validation controls: Verilog + a model of that Verilog
def mod_(ports, body): return "module TopModule(" + ", ".join(ports) + ");\n" + body + "endmodule\n"

CS_P = ["input [10:0] close_adder0", "input [10:0] close_adder1", "output close_eq", "output close_op_chg",
        "output [10:0] close_sum", "output reg [3:0] ff1_pred", "output reg [10:0] ff1_pred_onehot"]
def cs_v(abs_diff=True, f0_simple=True, pred_rev=False):
    a, b = "close_adder0", "close_adder1"
    s = (f"  wire lt = {a} < {b};\n  assign close_op_chg = lt;\n  assign close_eq = ({a} == {b});\n" +
         (f"  assign close_sum = lt ? ({b} - {a}) : ({a} - {b});\n" if abs_diff else f"  assign close_sum = {a} - {b};\n") +
         f"  wire [10:0] c = ~{b};\n  wire [10:0] t = {a} ^ c;\n  wire [10:0] g = {a} & c;\n  wire [10:0] z = ~{a} & ~c;\n"
         "  wire [10:0] f;\n  assign f[10] = (g[10] & ~z[9]) | (z[10] & ~g[9]);\n" +
         ("  assign f[0] = g[0] | z[0];\n" if f0_simple else "  assign f[0] = t[1] ? g[0] : z[0];\n") +
         "  genvar i;\n  generate for (i = 1; i < 10; i = i + 1) begin : gf\n"
         "    assign f[i] = t[i+1] ? ((g[i] & ~z[i-1]) | (z[i] & ~g[i-1])) : ((g[i] & ~g[i-1]) | (z[i] & ~z[i-1]));\n"
         "  end endgenerate\n"
         "  integer k;\n  always @(*) begin\n    ff1_pred = 4'd0;\n    ff1_pred_onehot = 11'd0;\n"
         "    for (k = 0; k < 11; k = k + 1)\n      if (f[k]) begin\n"
         + ("        ff1_pred = k;\n" if pred_rev else "        ff1_pred = 10 - k;\n") +
         "        ff1_pred_onehot = 11'd1 << k;\n      end\n  end\n")
    return mod_(CS_P, s)
def _close_f(a, b):
    c = ~b & mask(11); t = a ^ c; g = a & c; z = ~a & ~c & mask(11)
    F = ((bit(g, 10) & (1 - bit(z, 9))) | (bit(z, 10) & (1 - bit(g, 9)))) << 10 | (bit(g, 0) | bit(z, 0))
    for i in range(1, 10):
        F |= (((bit(g, i) & (1 - bit(z, i - 1))) | (bit(z, i) & (1 - bit(g, i - 1)))) if bit(t, i + 1) else
              ((bit(g, i) & (1 - bit(g, i - 1))) | (bit(z, i) & (1 - bit(z, i - 1))))) << i
    return F
def cs_m(abs_diff=True, f0_simple=True, pred_rev=False):
    def f(a, b):
        eq, chg = int(a == b), int(a < b)
        total = (b - a) if a < b else (a - b)
        if not abs_diff:
            total = (a - b) & mask(11)
        F = _close_f(a, b)
        if not f0_simple:
            c = ~b & mask(11)
            F = (F & ~1) | (bit(a & c, 0) if bit(a ^ c, 1) else bit(~a & ~c, 0))
        pr, oh = 0, 0
        for k in range(11):                         # ascending loop: the last (highest) set bit wins
            if bit(F, k):
                pr, oh = (k if pred_rev else 10 - k) & mask(4), 1 << k
        return (eq, chg, total, pr, oh)
    return f

SP_P = ["input cp0_idu_cskyee", "input [2:0] cp0_idu_frm", "input [1:0] cp0_idu_fs", "input [31:0] x_inst",
        "output x_fence", "output [2:0] x_fence_type", "output x_split", "output [9:0] x_split_long_type",
        "output [2:0] x_split_potnt", "output x_split_short", "output [2:0] x_split_short_potnt", "output [6:0] x_split_short_type"]
def sp_v(frm_check=True, odd_limit=27, fence1_all=True):
    E, I = "cp0_idu_cskyee", "x_inst"
    odd100 = " || ".join(f"{I}[31:27] == 5'd{v}" for v in range(1, odd_limit + 1, 2))
    odd101 = " || ".join(f"{I}[31:27] == 5'd{v}" for v in range(1, 16, 2))
    rdnz = f"({I}[11:7] != 5'd0)"
    fp = (f"  wire f1op = ({I}[31:27] == 5'b11000 || {I}[31:27] == 5'b11010) && {I}[24:22] == 3'b000 && {I}[6:0] == 7'b1010011;\n"
          f"  wire rmok = !({I}[14:12] == 3'b101 || {I}[14:12] == 3'b110)" +
          (f" && !({I}[14:12] == 3'b111 && cp0_idu_frm[2] && (cp0_idu_frm[1:0] != 2'b00));\n" if frm_check else ";\n"))
    lr = "5'b00011, 5'b00000, 5'b00001, 5'b00100, 5'b01000, 5'b01100, 5'b10000, 5'b10100, 5'b11000, 5'b11100"
    f1ops = "3'b001, 3'b010, 3'b011, 3'b101, 3'b110, 3'b111" if fence1_all else "3'b001, 3'b010, 3'b011"
    s = (f"  wire st0 = {rdnz} && (({I}[15:12] == 4'b1001 && {I}[6:0] == 7'b0000010) || {I}[6:0] == 7'b1101111 ||\n"
         f"             ({I}[14:12] == 3'b000 && {I}[6:0] == 7'b1100111));\n" + fp +
         f"  wire st1 = f1op && (cp0_idu_fs != 2'b00) && rmok;\n"
         f"  wire cust = {E} && {I}[6:0] == 7'b0001011;\n"
         f"  wire st2 = cust && (({I}[14:12] == 3'b100 && ({odd100})) || ({I}[14:12] == 3'b101 && ({odd101})));\n"
         f"  wire st3 = cust && (({I}[14:12] == 3'b100 && ({I}[31:27] == 5'b11100 || {I}[31:27] == 5'b11110 || {I}[31:27] == 5'b11111)) ||\n"
         f"                      ({I}[14:12] == 3'b101 && ({I}[31:27] == 5'b11100 || {I}[31:27] == 5'b11111)));\n"
         "  assign x_split_short_type = {3'b000, st3, st2, st1, st0};\n"
         "  assign x_split_short = |x_split_short_type;\n"
         "  assign x_split_short_potnt = {2'b00, st0 | st1 | st2 | st3};\n"
         f"  reg lt0;\n  always @(*) begin\n    lt0 = 1'b0;\n    if ({I}[14:13] == 2'b01 && {I}[6:0] == 7'b0101111) begin\n"
         f"      if ({I}[31:27] == 5'b00010 && {I}[24:20] == 5'b00000) lt0 = 1'b1;\n"
         f"      case ({I}[31:27])\n        {lr}: lt0 = 1'b1;\n        default: ;\n      endcase\n    end\n  end\n"
         "  assign x_split_long_type = {9'd0, lt0};\n  assign x_split = lt0;\n  assign x_split_potnt = {2'b00, lt0};\n"
         f"  wire ft0 = {E} && ({I} == 32'h0180000b || {I} == 32'h0190000b || {I} == 32'h01a0000b || {I} == 32'h01b0000b ||\n"
         f"                    {I} == 32'h0010000b || {I} == 32'h0020000b || {I} == 32'h0030000b);\n"
         f"  reg ft1;\n  always @(*) begin\n    ft1 = ({I} == 32'h10200073 || {I} == 32'h30200073 || {I} == 32'h10500073);\n"
         f"    if ({I}[6:0] == 7'b1110011)\n      case ({I}[14:12])\n        {f1ops}: ft1 = 1'b1;\n        default: ;\n      endcase\n  end\n"
         f"  wire ft2 = ({I}[14:12] == 3'b001 && {I}[6:0] == 7'b0001111) || ({I}[31:25] == 7'b0001001 && {I}[14:0] == 15'b000000001110011);\n"
         "  assign x_fence_type = {ft2, ft1, ft0};\n  assign x_fence = ft0 | ft1 | ft2;\n")
    return mod_(SP_P, s)
def sp_m(frm_check=True, odd_limit=27, fence1_all=True):
    def f(sk, frm, fs, I):
        o = list(dm_special(sk, frm, fs, I))
        fl = lambda h, l: bits(I, h, l)
        stype = o[7]
        if not frm_check:
            k1 = fl(31, 27) << 10 | fl(24, 22) << 7 | fl(6, 0)
            st1 = int(k1 in (0b11000_000_1010011, 0b11010_000_1010011) and fs != 0 and fl(14, 12) not in (5, 6))
            stype = (stype & ~2) | (st1 << 1)
        if odd_limit != 27 and sk and fl(6, 0) == 0b0001011 and fl(14, 12) == 0b100 and fl(31, 27) in range(odd_limit + 2, 28, 2):
            stype &= ~4
        o[7] = stype; o[5] = int(stype != 0); o[6] = int((stype & 15) != 0)
        if not fence1_all:
            ft1 = int(I in (0x10200073, 0x30200073, 0x10500073) or (fl(6, 0) == 0b1110011 and fl(14, 12) in (1, 2, 3)))
            o[1] = (o[1] & ~2) | (ft1 << 1); o[0] = int(o[1] != 0)
        return tuple(o)
    return f

BR_P = ["input [23:0] x", "output [11:0] inv", "output [11:0] r"]
def br_v(kind="exact"):
    if kind == "exact":
        return mod_(BR_P, "  wire [23:0] q = x / 24'd3329;\n  assign inv = q[11:0];\n  assign r = x % 24'd3329;\n")
    est = ("  wire [36:0] p = {13'd0, x} * 37'd5039;\n  wire [12:0] u = p[36:24];\n"
           "  wire [24:0] uq = {12'd0, u} * 25'd3329;\n  wire [24:0] rr = {1'b0, x} - uq;\n")
    if kind == "estimate":     # Barrett estimate without the final correction
        return mod_(BR_P, est + "  assign inv = u[11:0];\n  assign r = rr[11:0];\n")
    if kind == "strict":       # correction only when the estimate's remainder is strictly above 3329
        return mod_(BR_P, est + "  wire fix = rr > 25'd3329;\n  wire [24:0] r2 = rr - 25'd3329;\n  wire [12:0] u2 = u + 13'd1;\n"
                                "  assign inv = fix ? u2[11:0] : u[11:0];\n  assign r = fix ? r2[11:0] : rr[11:0];\n")
    if kind == "rounded":      # rounded quotient instead of floor
        return mod_(BR_P, "  wire [24:0] q = ({1'b0, x} + 25'd1664) / 25'd3329;\n  assign inv = q[11:0];\n  assign r = x % 24'd3329;\n")
def br_m(kind="exact"):
    def f(x):
        if kind == "exact":
            return ((x // 3329) & mask(12), x % 3329)
        if kind == "rounded":
            return (((x + 1664) // 3329) & mask(12), x % 3329)
        u = ((x * 5039) & mask(37)) >> 24
        rr = (x - u * 3329) & mask(25)
        if kind == "estimate":
            return (u & mask(12), rr & mask(12))
        if rr > 3329:
            return (((u + 1) & mask(13)) & mask(12), ((rr - 3329) & mask(25)) & mask(12))
        return (u & mask(12), rr & mask(12))
    return f

FP_P = ["input [10:0] expo", "input [51:0] frac", "output is_inf", "output is_SNaN", "output is_QNaN", "output is_zero", "output hidden"]
def fp_v(kind="ok"):
    s = ("  wire top = (expo == 11'h7ff);\n  wire rest0 = (frac[50:0] == 51'd0);\n  assign hidden = (expo != 11'd0);\n"
         "  assign is_inf = top & ~frac[51] & rest0;\n")
    if kind == "swap":
        s += "  assign is_SNaN = top & frac[51];\n  assign is_QNaN = top & ~frac[51] & ~rest0;\n"
    else:
        s += "  assign is_SNaN = top & ~frac[51] & ~rest0;\n  assign is_QNaN = top & frac[51];\n"
    if kind == "nosub":
        s += "  assign is_zero = ~hidden;\n"
    elif kind == "msb":
        s += "  assign is_zero = ~hidden & rest0;\n"
    else:
        s += "  assign is_zero = ~hidden & (frac == 52'd0);\n"
    return mod_(FP_P, s)
def fp_m(kind="ok"):
    def f(expo, frac):
        top = int(expo == 2047); rest0 = int(frac % 2 ** 51 == 0); m = frac >> 51; hid = int(expo != 0)
        inf = top & (1 - m) & rest0
        sn, qn = top & (1 - m) & (1 - rest0), top & m
        if kind == "swap":
            sn, qn = top & m, top & (1 - m) & (1 - rest0)
        zero = (1 - hid) & int(frac == 0)
        if kind == "nosub":
            zero = 1 - hid
        if kind == "msb":
            zero = (1 - hid) & rest0
        return (inf, sn, qn, zero, hid)
    return f

DC_P = ["input [11:0] op_i", "input [1:0] mode", "output reg [11:0] op_o"]
def dc_v(rounding=True, reduce=True, d1=5):
    r0, r1, r2 = (1, 2 ** (d1 - 1), 1024) if rounding else (0, 0, 0)
    s = ("  wire [23:0] prod = 24'd3329 * {12'd0, op_i};\n"
         "  wire [11:0] red = (op_i < 12'd3329) ? op_i : (op_i - 12'd3329);\n"
         "  reg [23:0] t;\n  always @(*) begin\n    t = 24'd0;\n    case (mode)\n"
         f"      2'd0: begin t = prod + 24'd{r0}; op_o = t[12:1]; end\n"
         f"      2'd1: begin t = prod + 24'd{r1}; op_o = t[{d1 + 11}:{d1}]; end\n"
         f"      2'd2: begin t = prod + 24'd{r2}; op_o = t[22:11]; end\n"
         f"      default: op_o = {'red' if reduce else 'op_i'};\n"
         "    endcase\n  end\n")
    return mod_(DC_P, s)
def dc_m(rounding=True, reduce=True, d1=5):
    def f(op, mode):
        if mode == 3:
            return ((op if op < 3329 else op - 3329) if reduce else op,)
        d = [1, d1, 11][mode]
        return ((((3329 * op + (2 ** (d - 1) if rounding else 0)) & mask(24)) >> d) & mask(12),)
    return f

DP_P = ["input [22:0] r", "output reg [3:0] r1", "output reg r_corner", "output z_nez"]
def dp_v(cmp="<=", corner_val=0, nez="r1"):
    body = ("  integer j;\n  reg found;\n  always @(*) begin\n    r1 = 4'd0;\n    r_corner = 1'b0;\n    found = 1'b0;\n"
            "    for (j = 0; j < 16; j = j + 1)\n"
            f"      if (!found && ({{9'd0, r}} {cmp} (2 * j + 1) * 261888)) begin\n        r1 = j;\n        found = 1'b1;\n      end\n"
            f"    if (!found) begin\n      r1 = 4'd{corner_val};\n      r_corner = 1'b1;\n    end\n  end\n")
    body += "  assign z_nez = (r1 != 4'd0);\n" if nez == "r1" else "  assign z_nez = (r1 != 4'd0) | r_corner;\n"
    return mod_(DP_P, body)
def dp_m(cmp="<=", corner_val=0, nez="r1"):
    def f(r):
        for j in range(16):
            if (r <= (2 * j + 1) * 261888) if cmp == "<=" else (r < (2 * j + 1) * 261888):
                return (j, 0, int(j != 0))
        return (corner_val, 1, int(corner_val != 0) | (1 if nez != "r1" else 0))
    return f

NC_P = ["input enable", "input [1:0] mode", "input [22:0] opa_i", "output invalid"]
def nc_v(upper="<=", swap01=False, use_en=True):
    b0, b1 = (261768, 524168) if swap01 else (524168, 261768)
    s = ("  reg [22:0] b;\n  always @(*) begin\n    case (mode)\n"
         f"      2'd0: b = 23'd{b0};\n      2'd1: b = 23'd{b1};\n      2'd2: b = 23'd261888;\n      default: b = 23'd0;\n    endcase\n  end\n"
         "  wire [22:0] hi = 23'd8380417 - b;\n"
         f"  assign invalid = {'enable && ' if use_en else ''}(opa_i >= b) && (opa_i {upper} hi);\n")
    return mod_(NC_P, s)
def nc_m(upper="<=", swap01=False, use_en=True):
    def f(en, mode, opa):
        B = ([261768, 524168] if swap01 else [524168, 261768] + [])[:2] + [261888, 0]
        B = B[mode]
        hi = 8380417 - B
        return (int((en == 1 or not use_en) and opa >= B and (opa <= hi if upper == "<=" else opa < hi)),)
    return f

SH_P = ["input [31:0] din", "input [4:0] shamt", "input right_nleft", "input rotate", "input arith", "output reg [31:0] dout"]
def sh_v(left_fill=True, right_src=31, use_rotate=False):
    lfill = "arith & din[0]" if left_fill else "1'b0"
    s = (f"  wire lf = {lfill};\n  wire rf = arith & din[{right_src}];\n"
         "  wire [31:0] lmask = ~(32'hffffffff << shamt);\n  wire [31:0] rmask = ~(32'hffffffff >> shamt);\n"
         "  always @(*) begin\n    if (!right_nleft)\n      dout = (din << shamt) | ({32{lf}} & lmask);\n"
         "    else\n      dout = (din >> shamt) | ({32{rf}} & rmask);\n")
    if use_rotate:
        s += ("    if (rotate)\n      dout = right_nleft ? ((din >> shamt) | (din << (6'd32 - {1'b0, shamt}))) :\n"
              "                           ((din << shamt) | (din >> (6'd32 - {1'b0, shamt})));\n")
    s += "  end\n"
    return mod_(SH_P, s)
def sh_m(left_fill=True, right_src=31, use_rotate=False):
    def f(din, shamt, rn, rot, ar):
        if use_rotate and rot:
            if rn:
                return (((din >> shamt) | (din << (32 - shamt))) & mask(32),)
            return (((din << shamt) | (din >> (32 - shamt))) & mask(32),)
        if not rn:
            fill = mask(shamt) if (left_fill and ar and din & 1) else 0
            return (((din << shamt) & mask(32)) | fill,)
        fill = (mask(32) ^ mask(32 - shamt)) if (ar and bit(din, right_src)) else 0
        return ((din >> shamt) | fill,)
    return f

XF_P = ["input [31:0] i_float", "output reg [15:0] o_fixed"]
def xf_v(kind="ok"):
    big = {"ok": "v = 24'd0;", "sat": "v = 24'hffffff;", "scale": "v = 24'd0;", "nan": "v = 24'd0;"}[kind]
    off = "8'd134" if kind == "scale" else "8'd135"
    s = ("  wire s = i_float[31];\n  wire [7:0] e = i_float[30:23];\n  wire [22:0] m = i_float[22:0];\n"
         "  reg [23:0] v;\n  always @(*) begin\n"
         f"    if (e <= 8'd135) v = {{1'b1, m}} >> ({off} - e);\n    else {big}\n"
         "    if (e == 8'hff && m == 23'd0) o_fixed = s ? 16'h8000 : 16'h7fff;\n"
         + ("    else if (e == 8'hff) o_fixed = s ? 16'h8000 : 16'h7fff;\n" if kind == "nan" else "") +
         "    else if (e == 8'd0) o_fixed = 16'd0;\n"
         "    else if (!s) o_fixed = (v > 24'd32767) ? 16'h7fff : v[15:0];\n"
         "    else o_fixed = (v > 24'd32768) ? 16'h8000 : (16'd0 - v[15:0]);\n  end\n")
    return mod_(XF_P, s)
def xf_m(kind="ok"):
    def f(x):
        S, E, M = x >> 31, (x >> 23) & 255, x & mask(23)
        if E == 255 and (M == 0 or kind == "nan"):
            return (0x8000 if S else 0x7FFF,)
        if E == 0:
            return (0,)
        if E <= 135:
            amt = ((134 if kind == "scale" else 135) - E) & 0xFF
            V = ((1 << 23) | M) >> amt
        else:
            V = mask(24) if kind == "sat" else 0
        if not S:
            return (0x7FFF if V > 32767 else V & mask(16),)
        return (0x8000 if V > 32768 else (-V) & mask(16),)
    return f

CC_P = ["input [7:0] rate", "input [43:0] signal_in", "output [15:0] signal_out"]
def cc_v(kind="ok"):
    def gain(r):
        if kind == "zero0" and r == 0:
            return 0
        if r == 0:
            return 28
        if kind == "floor":
            g = 0
            while 2 ** (g + 1) <= r ** 4:
                g += 1
            return min(g, 28)
        g = 0
        while r ** 4 > 2 ** g:
            g += 1
        return min(g, 28)
    lines = "".join(f"      8'd{r}: g = 5'd{gain(r)};\n" for r in range(108))
    off = "g + 5'd1" if kind == "slice" else "g"
    s = ("  reg [4:0] g;\n  always @(*) begin\n    case (rate)\n" + lines +
         "      default: g = 5'd28;\n    endcase\n  end\n"
         f"  wire [43:0] sh = signal_in >> ({off});\n  assign signal_out = sh[15:0];\n")
    return mod_(CC_P, s)
def cc_m(kind="ok"):
    def f(rate, sig):
        if kind == "zero0" and rate == 0:
            g = 0
        elif rate == 0:
            g = 28
        elif kind == "floor":
            g = 0
            while 2 ** (g + 1) <= rate ** 4:
                g += 1
            g = min(g, 28)
        else:
            g = 0
            while rate ** 4 > 2 ** g:
                g += 1
            g = min(g, 28)
        if kind == "slice":
            g += 1
        return ((sig >> g) & mask(16),)
    return f

CAND = {
 "c910_fadd_close_s0": [
  ("P1", "correct", "semantic_rewrite", "comparisons, a generate loop for F and an ascending priority loop", cs_v(), cs_m()),
  ("W1", "wrong", "signed_difference", "close_sum is a - b modulo 2^11 instead of |a - b|", cs_v(abs_diff=False), cs_m(abs_diff=False)),
  ("W2", "wrong", "f0_condition", "F[0] = G[0] when T[1] = 1, else Z[0]", cs_v(f0_simple=False), cs_m(f0_simple=False)),
  ("W3", "wrong", "pred_not_reversed", "ff1_pred = k instead of 10 - k", cs_v(pred_rev=True), cs_m(pred_rev=True)),
 ],
 "c910_decd_special": [
  ("P1", "correct", "semantic_rewrite", "named conditions, case lists for the long split and fence bit 1", sp_v(), sp_m()),
  ("W1", "wrong", "rounding_mode_ignored", "short-type bit 1 ignores the cp0_idu_frm check", sp_v(frm_check=False), sp_m(frm_check=False)),
  ("W2", "wrong", "short_list_cut", "short-type bit 2 stops at 23 instead of 27 for I[14:12] = 100", sp_v(odd_limit=23), sp_m(odd_limit=23)),
  ("W3", "wrong", "fence_csr_subset", "fence bit 1 only for I[14:12] = 001, 010, 011", sp_v(fence1_all=False), sp_m(fence1_all=False)),
 ],
 "abr_barrett": [
  ("P1", "correct", "semantic_rewrite", "Verilog / and % by the constant (tests whether the gate proves the natural form)", br_v("exact"), br_m("exact")),
  ("W1", "wrong", "no_correction", "Barrett estimate without the final correction step", br_v("estimate"), br_m("estimate")),
  ("W2", "wrong", "strict_correction", "correction only when the estimated remainder is > 3329", br_v("strict"), br_m("strict")),
  ("W3", "wrong", "rounded_quotient", "inv is the rounded rather than the floor quotient", br_v("rounded"), br_m("rounded")),
 ],
 "cva5_fp_special": [
  ("P1", "correct", "semantic_rewrite", "named predicates", fp_v("ok"), fp_m("ok")),
  ("W1", "wrong", "nan_kinds_swapped", "signalling and quiet NaN swapped", fp_v("swap"), fp_m("swap")),
  ("W2", "wrong", "no_subnormal", "is_zero = expo is 0 (subnormals reported as zero)", fp_v("nosub"), fp_m("nosub")),
  ("W3", "wrong", "zero_ignores_msb", "is_zero ignores frac[51]", fp_v("msb"), fp_m("msb")),
 ],
 "abr_decompress": [
  ("P1", "correct", "semantic_rewrite", "one 24-bit product, explicit bit slices per mode", dc_v(), dc_m()),
  ("W1", "wrong", "no_rounding", "the 2^(d-1) rounding term is left out", dc_v(rounding=False), dc_m(rounding=False)),
  ("W2", "wrong", "mode3_unreduced", "mode 3 passes op_i through without subtracting 3329", dc_v(reduce=False), dc_m(reduce=False)),
  ("W3", "wrong", "d_for_mode1", "mode 1 uses d = 4 instead of 5", dc_v(d1=4), dc_m(d1=4)),
 ],
 "abr_decompose_r1": [
  ("P1", "correct", "semantic_rewrite", "a search loop over the sixteen bounds", dp_v(), dp_m()),
  ("W1", "wrong", "strict_bounds", "r < (2j+1)G instead of r <= (2j+1)G", dp_v(cmp="<"), dp_m(cmp="<")),
  ("W2", "wrong", "corner_value", "r1 = 15 instead of 0 in the corner case", dp_v(corner_val=15), dp_m(corner_val=15)),
  ("W3", "wrong", "nez_includes_corner", "z_nez is also 1 in the corner case", dp_v(nez="corner"), dp_m(nez="corner")),
 ],
 "abr_norm_check": [
  ("P1", "correct", "semantic_rewrite", "bound selected by a case statement", nc_v(), nc_m()),
  ("W1", "wrong", "upper_exclusive", "the upper end 8380417 - B is excluded (boundary only; expected to need formal)", nc_v(upper="<"), nc_m(upper="<")),
  ("W2", "wrong", "modes_0_1_swapped", "the bounds of mode 0 and mode 1 are swapped", nc_v(swap01=True), nc_m(swap01=True)),
  ("W3", "wrong", "enable_ignored", "invalid does not depend on enable", nc_v(use_en=False), nc_m(use_en=False)),
 ],
 "hazard3_shift_barrel": [
  ("P1", "correct", "semantic_rewrite", "shift operators with fill masks", sh_v(), sh_m()),
  ("W1", "wrong", "left_zero_fill", "left shifts always fill with 0", sh_v(left_fill=False), sh_m(left_fill=False)),
  ("W2", "wrong", "right_fill_bit", "right shifts take the fill bit from din[30]", sh_v(right_src=30), sh_m(right_src=30)),
  ("W3", "wrong", "rotate_used", "rotate = 1 rotates (the input should have no effect)", sh_v(use_rotate=True), sh_m(use_rotate=True)),
 ],
}
CAND["uhd_float_to_fixed"] = [
  ("P1", "correct", "semantic_rewrite", "explicit magnitude, then saturation and negation", xf_v("ok"), xf_m("ok")),
  ("W1", "wrong", "large_saturate", "exponents 136-254 saturate instead of giving 0", xf_v("sat"), xf_m("sat")),
  ("W2", "wrong", "nan_as_inf", "E = 255 with M not 0 is treated as infinity", xf_v("nan"), xf_m("nan")),
  ("W3", "wrong", "scale_by_two", "V uses 2^(134 - E): every value doubled", xf_v("scale"), xf_m("scale")),
]
CAND["uhd_cic_dec_shifter"] = [
  ("P1", "correct", "semantic_rewrite", "gain table written out as a case statement, then one shift", cc_v("ok"), cc_m("ok")),
  ("W1", "wrong", "floor_gain", "g = floor(4 log2 rate) instead of the smallest g with rate^4 <= 2^g", cc_v("floor"), cc_m("floor")),
  ("W2", "wrong", "rate0_gain", "rate = 0 gives g = 0 instead of 28", cc_v("zero0"), cc_m("zero0")),
  ("W3", "wrong", "slice_off_by_one", "the output field starts at bit g + 1", cc_v("slice"), cc_m("slice")),
]
REF = {"c910_fadd_close_s0": ref_close, "c910_decd_special": ref_special, "abr_barrett": ref_barrett,
       "cva5_fp_special": ref_fpspecial, "abr_decompress": ref_decompress, "abr_decompose_r1": ref_decompose,
       "abr_norm_check": ref_norm, "hazard3_shift_barrel": ref_shift,
       "uhd_float_to_fixed": ref_xxf, "uhd_cic_dec_shifter": ref_cic}
DES = {"c910_fadd_close_s0": dm_close, "c910_decd_special": dm_special, "abr_barrett": dm_barrett,
       "cva5_fp_special": dm_fpspecial, "abr_decompress": dm_decompress, "abr_decompose_r1": dm_decompose,
       "abr_norm_check": dm_norm, "hazard3_shift_barrel": dm_shift,
       "uhd_float_to_fixed": dm_xxf, "uhd_cic_dec_shifter": dm_cic}
SCOPE = {
 "c910_fadd_close_s0": ["compare/equality/absolute difference", "F bit 10, bit 0 and bits 1-9 under both T cases", "F all zero"],
 "c910_decd_special": ["every short-type, long-type and fence pattern", "E gating", "fs and frm conditions", "constant-zero bits"],
 "abr_barrett": ["exact quotient and remainder", "quotient truncation above 4095"],
 "cva5_fp_special": ["exponent all ones / zero / other", "NaN kinds", "subnormal is not zero"],
 "abr_decompress": ["all four modes", "op_i >= 3329 in every mode", "12-bit truncation"],
 "abr_decompose_r1": ["every bound including equality", "corner case above 31 G"],
 "abr_norm_check": ["all four modes", "both ends of the interval", "enable = 0"],
 "hazard3_shift_barrel": ["left with arith and din[0]", "right logical and arithmetic", "rotate has no effect", "shamt 0"],
 "uhd_float_to_fixed": ["infinity, zero, subnormal, NaN", "every exponent 0-255 incl. the 136-254 zero band", "both saturation limits"],
 "uhd_cic_dec_shifter": ["every rate 0-255", "gain cap at 28", "slice position"],
}

def universe(tid):
    ws = [w for _, d, w in IFACE[tid] if d == "input"]
    nb = sum(ws)
    if nb <= 20:
        for v in range(1 << nb):
            vals, sh = [], nb
            for w in ws:
                sh -= w; vals.append((v >> sh) & mask(w))
            yield vals
        return
    rng = random.Random(20261028)
    for _ in range(100000):
        yield [rng.getrandbits(w) for w in ws]
    if tid == "c910_fadd_close_s0":
        for _ in range(30000):
            a = rng.getrandbits(11); dlt = rng.choice([0, 1, 2, 3, rng.getrandbits(3), rng.getrandbits(6)])
            yield [a, (a + rng.choice([-1, 1]) * dlt) & mask(11)]
    if tid == "c910_decd_special":
        pats = [(0xF07F, 0x9002), (0x7F, 0x6F), (0x707F, 0x67)]
        pats += [((0x1F << 27) | (7 << 22) | 0x7F, (v << 27) | 0x53) for v in (0b11000, 0b11010)]
        pats += [((0x1F << 27) | (7 << 12) | 0x7F, (v << 27) | (f3 << 12) | 0x0B) for f3 in (4, 5) for v in range(32)]
        pats += [((0x1F << 27) | (3 << 13) | 0x7F, (v << 27) | (1 << 13) | 0x2F) for v in range(32)]
        pats += [((0x1F << 27) | (0x1F << 20) | (3 << 13) | 0x7F, (0b00010 << 27) | (1 << 13) | 0x2F)]
        pats += [(mask(32), v) for v in (0x0180000B, 0x0190000B, 0x01A0000B, 0x01B0000B, 0x0010000B, 0x0020000B, 0x0030000B,
                                         0x10200073, 0x30200073, 0x10500073)]
        pats += [((7 << 12) | 0x7F, (f3 << 12) | 0x73) for f3 in range(8)]
        pats += [((7 << 12) | 0x7F, (1 << 12) | 0x0F), ((0x7F << 25) | 0x7FFF, (0b0001001 << 25) | 0x73)]
        for _ in range(60):
            for m, v in pats:
                I = (rng.getrandbits(32) & ~m) | v
                if rng.random() < 0.3:
                    I &= ~(0x1F << 7)
                yield [rng.getrandbits(1), rng.getrandbits(3), rng.getrandbits(2), I]
    if tid == "abr_barrett":
        for k in range(0, (1 << 24) // 3329 + 1):
            for dlt in (-1, 0, 1, 3328):
                x = k * 3329 + dlt
                if 0 <= x < (1 << 24):
                    yield [x]
    if tid == "cva5_fp_special":
        for e in (0, 1, 0x7FE, 0x7FF):
            for fr in (0, 1, 1 << 50, 1 << 51, (1 << 51) | 1, mask(51), mask(52)):
                yield [e, fr]
        for _ in range(20000):
            yield [rng.choice([0, 0x7FF]), rng.getrandbits(52) >> rng.randrange(53)]
    if tid == "abr_decompose_r1":
        for j in range(1, 33, 2):
            for dlt in (-1, 0, 1):
                v = j * G2 + dlt
                if 0 <= v < (1 << 23):
                    yield [v]
        for v in range(31 * G2 - 5, 1 << 23, 997):
            yield [v]
    if tid == "abr_norm_check":
        for en in (0, 1):
            for mode in range(4):
                for B in (524168, 261768, 261888, 0, 1):
                    for v in (B - 1, B, B + 1, 8380417 - B - 1, 8380417 - B, 8380417 - B + 1, mask(23)):
                        if 0 <= v < (1 << 23):
                            yield [en, mode, v]
    if tid == "uhd_float_to_fixed":
        for e in range(256):
            for _ in range(200):
                yield [(rng.getrandbits(1) << 31) | (e << 23) | (rng.getrandbits(23) >> rng.randrange(24))]
            for mm in (0, 1, mask(23)):
                for sg in (0, 1):
                    yield [(sg << 31) | (e << 23) | mm]
    if tid == "uhd_cic_dec_shifter":
        for r in range(256):
            for _ in range(200):
                yield [r, rng.getrandbits(44)]
    if tid == "hazard3_shift_barrel":
        for _ in range(20000):
            yield [rng.getrandbits(32), rng.getrandbits(5), rng.getrandbits(1), rng.getrandbits(1), 1]
        for sh in range(32):
            for rn in (0, 1):
                for din in (0, 1, mask(32), 1 << 31, (1 << 31) | 1, 0x7FFFFFFE):
                    for ar in (0, 1):
                        yield [din, sh, rn, 0, ar]
                        yield [din, sh, rn, 1, ar]

def check(only=None):
    rep = {}
    for tid in IFACE:
        if only and tid not in only:
            continue
        uni = list(universe(tid))
        dis = [v for v in uni if tuple(REF[tid](*v)) != tuple(DES[tid](*v))]
        cands = {}
        for cid, exp, kind, desc, code, model in CAND[tid]:
            n = sum(1 for v in uni if tuple(model(*v)) != tuple(REF[tid](*v)))
            cands[cid] = {"expect": exp, "distinguishing_inputs": n}
            assert (n == 0) == (exp == "correct"), (tid, cid, n)
        rep[tid] = {"inputs_checked": len(uni), "exhaustive": sum(w for _, d, w in IFACE[tid] if d == "input") <= 20,
                    "description_vs_reference_disagreements": len(dis), "candidates": cands}
        assert not dis, (tid, dis[:5])
        print(tid, json.dumps(rep[tid]), flush=True)
    return rep

if __name__ == "__main__":
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    r = check(only)
    if not only:
        (HERE / "model_checks_r6.json").write_text(json.dumps(r, indent=1) + "\n")
    if "--repo" in sys.argv:
        import build_r6
        build_r6.main(sys.modules[__name__], r)
