"""Next source wave r5 (2026-10-25): seven single-file combinational tasks.

Reference models are transcribed from the pinned SOURCE files; description models are written from the
DESCRIPTION TEXT only. Modes:
  python3 gen_r5.py            model checks only (no repository imports)
  python3 gen_r5.py --repo     also pin sources, write the r5 registry, offline screen, specs and packages
Everything is written to new paths only; an existing file with different content stops the run.
"""
import json, hashlib, os, pathlib, random, re, sys

HERE = pathlib.Path(__file__).resolve().parent
CLONES = [pathlib.Path(p) for p in os.environ.get("R5_CLONES", "").split(":") if p] or \
         [pathlib.Path.home() / "a3/gh", pathlib.Path.home() / "a3/gh5"]

def mask(n): return (1 << n) - 1
def bit(x, i): return (x >> i) & 1
def sext(x, n): return x - (1 << n) if x >> (n - 1) else x

SRC = {  # task -> (clone dir, commit, path, top, project, url, licence, evidence, relationship group, note)
 "j80_scancode_translator": ("jamieiles_80x86", "a12778b40ae905f82eb2c23ea4ac037f98099fae", "fpga/ps2/ScancodeTranslator.sv",
     "ScancodeTranslator", "80x86", "https://github.com/jamieiles/80x86", "GPL-3.0-or-later",
     "per-file GPL-3.0-or-later header; repository COPYING", "jamieiles", "new author"),
 "hazard3_onehot_encode": ("Wren6991_Hazard3", "8af992930f71a69b0e06c38734c1094f41a05ca0", "hdl/arith/hazard3_onehot_encode.v",
     "hazard3_onehot_encode", "Hazard3", "https://github.com/Wren6991/Hazard3", "Apache-2.0",
     "per-file SPDX Apache-2.0; repository LICENSE", "wren6991", "new author (also RISCBoy, not used)"),
 "pulp_divsqrt_iteration": ("pulp-platform_fpu_div_sqrt_mvp", "917dd79cb2dc1a8f43df1a84e0e4231508a980e9",
     "hdl/iteration_div_sqrt_mvp.sv", "iteration_div_sqrt_mvp", "fpu_div_sqrt_mvp",
     "https://github.com/pulp-platform/fpu_div_sqrt_mvp", "SHL-0.51", "per-file Solderpad 0.51 header; repository LICENSE",
     "pulp-platform", "PULP/ETH group; related to common_cells, fpnew and cv32e40p (ex-RI5CY) -- keep together with cv32e40p tasks"),
 "c906_ifu_pre_decd": ("T-head-Semi_openc906", "b0c06eb1f8b3bae663bd8b87eac89ff48e68a57f",
     "C906_RTL_FACTORY/gen_rtl/ifu/rtl/aq_ifu_pre_decd.v", "aq_ifu_pre_decd", "openc906",
     "https://github.com/T-head-Semi/openc906", "Apache-2.0", "LICENSE + per-file Apache header", "openc906", "same project as b4 booth/plic"),
 "c906_fcnvt_xtoh_sh": ("T-head-Semi_openc906", "b0c06eb1f8b3bae663bd8b87eac89ff48e68a57f",
     "C906_RTL_FACTORY/gen_rtl/vfalu/rtl/aq_fcnvt_xtoh_sh.v", "aq_fcnvt_xtoh_sh", "openc906",
     "https://github.com/T-head-Semi/openc906", "Apache-2.0", "LICENSE + per-file Apache header", "openc906",
     "fills openc906 to the cap of 4"),
 "jt51_pm": ("jotego_jt51", "2ca6601e6e69e1a3a529920506ee0657ccd30513", "hdl/jt51_pm.v", "jt51_pm", "jt51",
     "https://github.com/jotego/jt51", "GPL-3.0-or-later", "LICENSE + per-file GPL header", "jotego",
     "jotego group (b4 has four jotego tasks)"),
 "jt12_eg_step": ("jotego_jt12", "efa4068a12c9771643fb98bcaaea58c860f5b000", "hdl/jt12_eg_step.v", "jt12_eg_step", "jt12",
     "https://github.com/jotego/jt12", "GPL-3.0-or-later", "LICENSE + per-file GPL header", "jotego",
     "fills jt12 to the cap of 4; jotego group"),
}
PARAMS = {"hazard3_onehot_encode": {"W_REQ": 16}, "pulp_divsqrt_iteration": {"WIDTH": 25}}

def src_path(tid):
    d, _, p = SRC[tid][0], SRC[tid][1], SRC[tid][2]
    for c in CLONES:
        if (c / d / p).is_file():
            return c / d / p
    raise FileNotFoundError(tid)

# ============================================================== reference models (from source)
_sc = src_path("j80_scancode_translator").read_text()
SCAN = {int(a, 16): int(b, 16) for a, b in re.findall(r"8'h([0-9a-fA-F]{2}):\s*scancode_out\s*=\s*8'h([0-9a-fA-F]{2});", _sc)}
assert "default: scancode_out = 8'h00;" in _sc and len(SCAN) >= 70
def ref_scan(x): return (SCAN.get(x, 0),)

def ref_oh_encode(req):                     # hazard3_onehot_encode, W_REQ=16, W_GNT=4
    g = 0
    for i in range(16):
        if bit(req, i):
            g |= i
    return (g,)

def ref_divsqrt(A, B, div_en, start_dly, sqrt_en, D):     # iteration_div_sqrt_mvp, WIDTH=25
    d0, d1 = bit(D, 0), bit(D, 1)
    Dout = (1 - d0) | ((1 - (d1 ^ d0)) << 1)
    cin = 0 if div_en else (sqrt_en & (d1 | d0))
    s = A + B + cin
    return (Dout, s & mask(25), (s >> 25) & 1)

def ref_predecd(A, v0, B, v1):              # aq_ifu_pre_decd
    f = lambda x, hi, lo: (x >> lo) & mask(hi - lo + 1)
    rep = lambda b, n: mask(n) if b else 0
    bt = f(A, 6, 0) == 0b1100011
    bimm = (rep(bit(A, 31), 28) << 12) | (bit(A, 7) << 11) | (f(A, 30, 25) << 5) | (f(A, 11, 8) << 1)
    jt = f(A, 6, 0) == 0b1101111
    jimm = (rep(bit(A, 31), 20) << 20) | (f(A, 19, 12) << 12) | (bit(A, 20) << 11) | (f(A, 30, 21) << 1)
    jr = f(A, 6, 0) == 0b1100111 and f(A, 19, 15) == 1 and f(A, 11, 7) != 1
    jl = jt and f(A, 11, 7) == 1
    jlr = f(A, 6, 0) == 0b1100111 and f(A, 11, 7) == 1
    def ccb(x): return ((f(x, 15, 13) << 2) | f(x, 1, 0)) in (0b11001, 0b11101)
    def ccbimm(x): return (rep(bit(x, 12), 32) << 8) | (f(x, 6, 5) << 6) | (bit(x, 2) << 5) | (f(x, 11, 10) << 3) | (f(x, 4, 3) << 1)
    def ccj(x): return ((f(x, 15, 13) << 2) | f(x, 1, 0)) == 0b10101
    def ccjimm(x): return (rep(bit(x, 12), 29) << 11) | (bit(x, 8) << 10) | (f(x, 10, 9) << 8) | (bit(x, 6) << 7) | \
                          (bit(x, 7) << 6) | (bit(x, 2) << 5) | (bit(x, 11) << 4) | (f(x, 5, 3) << 1)
    def ccjr(x): return f(x, 6, 0) == 0b10 and f(x, 15, 12) == 0b1000 and f(x, 11, 7) == 1
    def ccjl(x): return ccj(x) and not bit(x, 15)
    def ccjlr(x): return f(x, 6, 0) == 0b10 and f(x, 15, 12) == 0b1001 and f(x, 11, 7) != 0
    imm0 = (bimm if bt else 0) | (jimm if jt else 0) | (ccbimm(A) if ccb(A) else 0) | (ccjimm(A) if ccj(A) else 0)
    bt1 = f(B, 6, 0) == 0b1100011
    imm1 = (ccbimm(B) if ccb(B) else 0) | (ccjimm(B) if ccj(B) else 0)
    br0 = int(bool(v0) and (bt or ccb(A))); jmp0 = int(bool(v0) and (jt or ccj(A)))
    link0 = int(bool(v0) and (jl or jlr or ccjl(A) or ccjlr(A))); ret0 = int(bool(v0) and (jr or ccjr(A)))
    raw1 = int(bt1 or ccb(B))
    br1 = int(bool(v1) and raw1); jmp1 = int(bool(v1) and ccj(B))
    link1 = int(bool(v1) and (ccjl(B) or ccjlr(B))); ret1 = int(bool(v1) and ccjr(B))
    i32 = int(f(A, 1, 0) == 3)
    return (br0, br1, raw1, imm0, imm1, i32, jmp0, jmp1, link0, link1, ret0, ret1)

def ref_xtoh(cnt, src):                     # aq_fcnvt_xtoh_sh
    for k in range(10):
        if cnt == 0xFF1 - k:
            n = 9 - k
            fv = (1 << n) | (src >> (52 - n) if n else 0)
            fx = ((src & mask(52 - n)) << (2 + n)) & mask(54)
            return (fv & mask(11), fx)
    if cnt == 0xFE7:
        return (0, (1 << 53) | (src << 1))
    if cnt == 0xFE6:
        return (0, (1 << 52) | src)
    return (0, 1 << 51)

SAT = (7 << 10) | (14 << 6) | 63
def ref_pm(kc, kf, mod, add):               # jt51_pm
    if kc & 3 == 3:
        t = kc + 1; carry = (t >> 7) & 1; kcin = t & 0x7F
    else:
        carry = 0; kcin = kc
    lo = kcin & 15
    lim = (mod + kf) & 0x3FF
    if lo in (1, 5, 9, 13):
        extra = 2 if lim >= 384 else 1 if lim >= 192 else 0
    elif lo in (2, 6, 10, 14):
        extra = 3 if lim >= 512 else 2 if lim >= 320 else 1 if lim >= 128 else 0
    else:
        extra = 2 if lim >= 448 else 1 if lim >= 256 else 0
    k0 = ((kcin << 6 | kf) + (extra << 6) + mod) & 0x3FFF
    k1 = (k0 + 64) & 0x3FFF if (k0 >> 6) & 3 == 3 else k0
    slim = sext((mod - kf) & 0x3FF, 10)
    if lo in (1, 5, 9, 13):
        se = 2 if slim >= 321 else 1 if slim >= 129 else 0
    elif lo in (2, 6, 10, 14):
        se = 2 if slim >= 385 else 1 if slim >= 193 else 0
    else:
        se = 3 if slim >= 449 else 2 if slim >= 257 else 1 if slim >= 65 else 0
    s0 = ((kcin << 6 | kf) - (se << 6) - mod) & 0x3FFF
    s1 = (s0 - 64) & 0x3FFF if (s0 >> 6) & 3 == 3 else s0
    if add:
        return (SAT if (bit(k1, 13) or carry) else k1 & 0x1FFF,)
    return (SAT if carry else (0 if bit(s1, 13) else s1 & 0x1FFF),)

def ref_egstep(attack, base_rate, keycode, eg_cnt, cnt_in, ks):   # jt12_eg_step
    if base_rate == 0:
        pre = 0
    else:
        pre = (base_rate << 1) + {3: keycode, 2: keycode >> 1, 1: keycode >> 2, 0: keycode >> 3}[ks]
    rate = 63 if bit(pre, 6) else pre & 63
    m = ((rate >> 2) + 1) & 31 if attack else rate >> 2
    c = (eg_cnt >> (12 - m)) & 7 if m <= 11 else eg_cnt & 7
    r10 = rate & 3
    if rate >> 4 == 3:
        idx = 0xFF if (rate >> 2 == 15 and attack) else [0x00, 0x88, 0xAA, 0xEE][r10]
    else:
        idx = 0xFE if (rate >> 2 == 0 and not attack) else [0xAA, 0xEA, 0xEE, 0xFE][r10]
    step = 0 if (rate >> 1) == 0 else bit(idx, c)
    return (c & 1, step, rate, int((c & 1) != cnt_in))

# ============================================================== descriptions
COMB = "It is purely combinational: the outputs depend only on the current inputs. "
D = {}
D["j80_scancode_translator"] = (
 "This circuit translates a PS/2 keyboard scan code from scan-code set 2 to the matching code in set 1. " + COMB +
 "The output is given by this table, written as scancode_in -> scancode_out in hex. Use exactly these values. " +
 ", ".join(f"{k:02X} -> {v:02X}" for k, v in sorted(SCAN.items())) +
 ". Every input value not listed gives scancode_out = 00.")
D["hazard3_onehot_encode"] = (
 "This circuit turns a 16-bit request vector into a 4-bit position number. " + COMB +
 "Number the bits of req from 0 (least significant) to 15. gnt is the bitwise OR of the 4-bit position numbers of "
 "every bit of req that is 1, and gnt = 0 when req is all zeros. So when exactly one bit of req is 1, gnt is that "
 "bit's position; when several bits are 1, their position numbers are ORed together bit by bit (they are not added "
 "and no bit takes priority). For example (hex), req = 0020 gives gnt = 5; req = 0006 (bits 1 and 2) gives gnt = 3; "
 "req = 8001 gives gnt = F; req = 0100 gives gnt = 8.")
D["pulp_divsqrt_iteration"] = (
 "This circuit is one iteration step of a shared non-restoring divide / square-root unit. " + COMB +
 "All values are unsigned; bit 0 is the least significant bit.\n"
 " - D_DO[0] is the inverse of D_DI[0], and D_DO[1] is the inverse of (D_DI[1] XOR D_DI[0]).\n"
 " - The carry-in c is 0 when Div_enable_SI is 1. When Div_enable_SI is 0, c = 1 only if Sqrt_enable_SI is 1 and at "
 "least one of D_DI[1], D_DI[0] is 1; otherwise c = 0.\n"
 " - The 26-bit sum A_DI + B_DI + c is computed exactly; Sum_DO is its low 25 bits and Carry_out_DO is bit 25.\n"
 " - Div_start_dly_SI has no effect on any output.")
D["c906_ifu_pre_decd"] = (
 "This circuit pre-decodes RISC-V instructions for branch prediction: it spots branches, jumps, calls and returns and "
 "extracts their immediate offsets. " + COMB +
 "Let A = ipack_pred_inst0 (a 32-bit instruction slot; it may also hold a 16-bit compressed instruction in its low half) "
 "and B = ipack_pred_inst1 (a 16-bit slot). Bit 0 is the least significant bit; field values below are binary. "
 "In the rules, X stands for A or for B as stated.\n"
 "Conditions on A (32-bit forms):\n"
 " - Bt: A[6:0] = 1100011. Jt: A[6:0] = 1101111. Jl: Jt and A[11:7] = 00001.\n"
 " - Jr: A[6:0] = 1100111 and A[19:15] = 00001 and A[11:7] is not 00001. Jlr: A[6:0] = 1100111 and A[11:7] = 00001.\n"
 "Conditions on a 16-bit form X (applied to A and, separately, to B):\n"
 " - Cb(X): the 5-bit value {X[15:13], X[1:0]} is 11001 or 11101. Cj(X): {X[15:13], X[1:0]} = 10101.\n"
 " - Cjr(X): X[6:0] = 0000010 and X[15:12] = 1000 and X[11:7] = 00001.\n"
 " - Cjl(X): Cj(X) and X[15] = 0. Cjlr(X): X[6:0] = 0000010 and X[15:12] = 1001 and X[11:7] is not 00000.\n"
 "Immediates (40 bits; '{n of b}' means bit b repeated n times; the last bit listed is bit 0):\n"
 " - Ib = {28 of A[31]}, A[7], A[30:25], A[11:8], 0. Ij = {20 of A[31]}, A[19:12], A[20], A[30:21], 0.\n"
 " - Icb(X) = {32 of X[12]}, X[6:5], X[2], X[11:10], X[4:3], 0. Icj(X) = {29 of X[12]}, X[8], X[10:9], X[6], X[7], X[2], "
 "X[11], X[5:3], 0.\n"
 "Outputs for slot 0 (v0 = ipack_pred_inst0_vld):\n"
 " - pred_br_vld0 = v0 AND (Bt OR Cb(A)). pred_jmp_vld0 = v0 AND (Jt OR Cj(A)).\n"
 " - pred_link_vld0 = v0 AND (Jl OR Jlr OR Cjl(A) OR Cjlr(A)). pred_ret_vld0 = v0 AND (Jr OR Cjr(A)).\n"
 " - pred_imm0 = bitwise OR of: Ib if Bt, Ij if Jt, Icb(A) if Cb(A), Icj(A) if Cj(A) (each term is 0 when its "
 "condition is false). pred_imm0 does not depend on v0.\n"
 " - pred_inst0_32 = 1 when A[1:0] = 11, else 0.\n"
 "Outputs for slot 1 (v1 = ipack_pred_inst1_vld; Bt1 means B[6:0] = 1100011):\n"
 " - pred_br_vld1_raw = Bt1 OR Cb(B) (not gated by v1). pred_br_vld1 = v1 AND pred_br_vld1_raw.\n"
 " - pred_jmp_vld1 = v1 AND Cj(B). pred_link_vld1 = v1 AND (Cjl(B) OR Cjlr(B)). pred_ret_vld1 = v1 AND Cjr(B).\n"
 " - pred_imm1 = bitwise OR of Icb(B) if Cb(B) and Icj(B) if Cj(B) (0 when neither holds); it does not depend on v1.")
D["c906_fcnvt_xtoh_sh"] = (
 "This circuit is the alignment shifter of a floating-point narrowing conversion. " + COMB +
 "Read xtoh_sh_cnt as a 12-bit unsigned number in hex and let S = xtoh_sh_src (52 bits, bit 0 least significant).\n"
 " - When xtoh_sh_cnt = FF1 - k for k = 0 to 9 (that is, FF1 down to FE8), let n = 9 - k. Then xtoh_sh_f_v (11 bits) = "
 "2^n + (the top n bits of S, that is S[51:52-n], read as a number; this part is 0 when n = 0), and xtoh_sh_f_x "
 "(54 bits) = the low 52 - n bits of S, S[51-n:0], followed by 2 + n zero bits.\n"
 " - When xtoh_sh_cnt = FE7: xtoh_sh_f_v = 0 and xtoh_sh_f_x = a 1, then all 52 bits of S, then one 0 (bit 53 is 1).\n"
 " - When xtoh_sh_cnt = FE6: xtoh_sh_f_v = 0 and xtoh_sh_f_x = the two bits 01 followed by all 52 bits of S "
 "(bit 53 is 0, bit 52 is 1).\n"
 " - For every other value of xtoh_sh_cnt: xtoh_sh_f_v = 0 and xtoh_sh_f_x has only bit 51 set.\n"
 "For example, xtoh_sh_cnt = FF1 gives xtoh_sh_f_v = 200 + S[51:43] (hex) and xtoh_sh_f_x = S[42:0] followed by "
 "11 zero bits; xtoh_sh_cnt = FE8 gives xtoh_sh_f_v = 1 and xtoh_sh_f_x = S followed by 2 zero bits.")
D["jt51_pm"] = (
 "This circuit applies pitch modulation to an FM-synthesis key code. " + COMB +
 "All values are unsigned unless stated; bit 0 is the least significant bit; the result kcex is 13 bits.\n"
 " - First adjust the key code: when kc_I[1:0] = 11, let t = kc_I + 1 as an 8-bit number, K = t[6:0] and o = t[7]; "
 "otherwise K = kc_I and o = 0. Let g = K[3:0]. The value Z = 1FBF (hex) is used as the saturated result.\n"
 " - Adding (add = 1): let L = mod_I + kf_I. A correction e is chosen: if g is 1, 5, 9 or 13: e = 2 when L >= 384, "
 "else 1 when L >= 192, else 0. If g is 2, 6, 10 or 14: e = 3 when L >= 512, else 2 when L >= 320, else 1 when "
 "L >= 128, else 0. For every other g: e = 2 when L >= 448, else 1 when L >= 256, else 0. Let P = 64*K + kf_I + 64*e "
 "+ mod_I, and let Q = P + 64 when bits 7 and 6 of P are both 1, otherwise Q = P. kcex = Z when Q >= 8192 or o = 1; "
 "otherwise kcex = Q.\n"
 " - Subtracting (add = 0): let M = mod_I - kf_I as a signed number (it lies between -63 and 511). A correction f is "
 "chosen: if g is 1, 5, 9 or 13: f = 2 when M >= 321, else 1 when M >= 129, else 0. If g is 2, 6, 10 or 14: f = 2 "
 "when M >= 385, else 1 when M >= 193, else 0. For every other g: f = 3 when M >= 449, else 2 when M >= 257, else 1 "
 "when M >= 65, else 0. Let R = 64*K + kf_I - 64*f - mod_I, taken modulo 16384 (a 14-bit value, so a negative "
 "difference wraps around), and let T = (R - 64) modulo 16384 when bits 7 and 6 of R are both 1, otherwise T = R. "
 "kcex = Z when o = 1; otherwise kcex = 0 when bit 13 of T is 1, and kcex = T otherwise.")
D["jt12_eg_step"] = (
 "This circuit computes the envelope rate of an FM-synthesis operator and decides whether the envelope advances on the "
 "current tick. " + COMB + "All values are unsigned; bit 0 is the least significant bit.\n"
 " - Rate: p = 0 when base_rate = 0. Otherwise p = 2*base_rate + (keycode divided by 2^(3 - ks), rounded down), i.e. "
 "keycode / 8 when ks = 0, keycode / 4 when ks = 1, keycode / 2 when ks = 2 and keycode itself when ks = 3. "
 "rate (6 bits) = 63 when p >= 64, and p otherwise.\n"
 " - Selector: m = rate[5:2] + 1 when attack is 1, and m = rate[5:2] when attack is 0 (so m is 0 to 16).\n"
 " - Tick field: c (3 bits) = eg_cnt[14-m : 12-m] when m is 0 to 11, and c = eg_cnt[2:0] when m is 12 or more.\n"
 " - Pattern (8 bits, written with bit 7 first): when rate[5:4] = 11: the pattern is 11111111 if rate[5:2] = 1111 and "
 "attack = 1; otherwise it is chosen by rate[1:0]: 00 -> 00000000, 01 -> 10001000, 10 -> 10101010, 11 -> 11101110. "
 "When rate[5:4] is not 11: the pattern is 11111110 if rate[5:2] = 0000 and attack = 0; otherwise by rate[1:0]: "
 "00 -> 10101010, 01 -> 11101010, 10 -> 11101110, 11 -> 11111110.\n"
 " - step = 0 when rate[5:1] = 00000; otherwise step = bit number c of the pattern.\n"
 " - cnt_lsb = c[0], and sum_up = 1 exactly when c[0] differs from cnt_in.")

# ============================================================== description-only models
_tab = D["j80_scancode_translator"].split("Use exactly these values. ")[1].split(". Every")[0]
DM_SCAN = {int(a, 16): int(b, 16) for a, b in (it.split(" -> ") for it in _tab.split(", "))}
def dm_scan(x): return (DM_SCAN.get(x, 0),)
def dm_oh_encode(req):
    g = 0
    for p in range(16):
        if (req >> p) % 2:
            g = g | p
    return (g,)
def dm_divsqrt(A, B, de, sd, se, D):
    d1, d0 = D // 2, D % 2
    c = 0 if de else (1 if (se and (d1 or d0)) else 0)
    s = A + B + c
    return ((1 - d0) + 2 * (1 - (d1 ^ d0)), s % 2 ** 25, s // 2 ** 25)
def _bits(x, hi, lo): return (x >> lo) % 2 ** (hi - lo + 1)
def _cat(parts):  # list of (value, width), first is most significant
    v = 0
    for val, w in parts:
        v = v * 2 ** w + val % 2 ** w
    return v
def dm_predecd(A, v0, B, v1):
    rep = lambda b, n: (2 ** n - 1) if b else 0
    Bt = _bits(A, 6, 0) == 0b1100011; Jt = _bits(A, 6, 0) == 0b1101111; Jl = Jt and _bits(A, 11, 7) == 1
    Jr = _bits(A, 6, 0) == 0b1100111 and _bits(A, 19, 15) == 1 and _bits(A, 11, 7) != 1
    Jlr = _bits(A, 6, 0) == 0b1100111 and _bits(A, 11, 7) == 1
    Cb = lambda X: _cat([(_bits(X, 15, 13), 3), (_bits(X, 1, 0), 2)]) in (0b11001, 0b11101)
    Cj = lambda X: _cat([(_bits(X, 15, 13), 3), (_bits(X, 1, 0), 2)]) == 0b10101
    Cjr = lambda X: _bits(X, 6, 0) == 2 and _bits(X, 15, 12) == 8 and _bits(X, 11, 7) == 1
    Cjl = lambda X: Cj(X) and _bits(X, 15, 15) == 0
    Cjlr = lambda X: _bits(X, 6, 0) == 2 and _bits(X, 15, 12) == 9 and _bits(X, 11, 7) != 0
    Ib = _cat([(rep(_bits(A, 31, 31), 28), 28), (_bits(A, 7, 7), 1), (_bits(A, 30, 25), 6), (_bits(A, 11, 8), 4), (0, 1)])
    Ij = _cat([(rep(_bits(A, 31, 31), 20), 20), (_bits(A, 19, 12), 8), (_bits(A, 20, 20), 1), (_bits(A, 30, 21), 10), (0, 1)])
    Icb = lambda X: _cat([(rep(_bits(X, 12, 12), 32), 32), (_bits(X, 6, 5), 2), (_bits(X, 2, 2), 1), (_bits(X, 11, 10), 2),
                          (_bits(X, 4, 3), 2), (0, 1)])
    Icj = lambda X: _cat([(rep(_bits(X, 12, 12), 29), 29), (_bits(X, 8, 8), 1), (_bits(X, 10, 9), 2), (_bits(X, 6, 6), 1),
                          (_bits(X, 7, 7), 1), (_bits(X, 2, 2), 1), (_bits(X, 11, 11), 1), (_bits(X, 5, 3), 3), (0, 1)])
    imm0 = (Ib if Bt else 0) | (Ij if Jt else 0) | (Icb(A) if Cb(A) else 0) | (Icj(A) if Cj(A) else 0)
    imm1 = (Icb(B) if Cb(B) else 0) | (Icj(B) if Cj(B) else 0)
    raw1 = 1 if (_bits(B, 6, 0) == 0b1100011 or Cb(B)) else 0
    b = lambda x: 1 if x else 0
    return (b(v0 and (Bt or Cb(A))), b(v1 and raw1), raw1, imm0, imm1, b(_bits(A, 1, 0) == 3), b(v0 and (Jt or Cj(A))),
            b(v1 and Cj(B)), b(v0 and (Jl or Jlr or Cjl(A) or Cjlr(A))), b(v1 and (Cjl(B) or Cjlr(B))),
            b(v0 and (Jr or Cjr(A))), b(v1 and Cjr(B)))
def dm_xtoh(cnt, S):
    if 0xFE8 <= cnt <= 0xFF1:
        k = 0xFF1 - cnt; n = 9 - k
        top = S // 2 ** (52 - n) if n else 0
        return (2 ** n + top, (S % 2 ** (52 - n)) * 2 ** (2 + n))
    if cnt == 0xFE7:
        return (0, 2 ** 53 + S * 2)
    if cnt == 0xFE6:
        return (0, 2 ** 52 + S)
    return (0, 2 ** 51)
def dm_pm(kc, kf, mod, add):
    if kc % 4 == 3:
        t = (kc + 1) % 256; K, o = t % 128, t // 128
    else:
        K, o = kc, 0
    g = K % 16; Z = 0x1FBF
    if add:
        L = mod + kf
        if g in (1, 5, 9, 13): e = 2 if L >= 384 else (1 if L >= 192 else 0)
        elif g in (2, 6, 10, 14): e = 3 if L >= 512 else (2 if L >= 320 else (1 if L >= 128 else 0))
        else: e = 2 if L >= 448 else (1 if L >= 256 else 0)
        P = 64 * K + kf + 64 * e + mod
        Q = P + 64 if (P // 64) % 4 == 3 else P
        return (Z if (Q >= 8192 or o) else Q,)
    M = mod - kf
    if g in (1, 5, 9, 13): f = 2 if M >= 321 else (1 if M >= 129 else 0)
    elif g in (2, 6, 10, 14): f = 2 if M >= 385 else (1 if M >= 193 else 0)
    else: f = 3 if M >= 449 else (2 if M >= 257 else (1 if M >= 65 else 0))
    R = (64 * K + kf - 64 * f - mod) % 16384
    T = (R - 64) % 16384 if (R // 64) % 4 == 3 else R
    if o: return (Z,)
    return (0 if T >= 8192 else T,)
def dm_egstep(attack, base_rate, keycode, eg_cnt, cnt_in, ks):
    p = 0 if base_rate == 0 else 2 * base_rate + keycode // 2 ** (3 - ks)
    rate = 63 if p >= 64 else p
    m = rate // 4 + 1 if attack else rate // 4
    c = (eg_cnt >> (12 - m)) % 8 if m <= 11 else eg_cnt % 8
    if rate // 16 == 3:
        pat = "11111111" if (rate // 4 == 15 and attack) else ["00000000", "10001000", "10101010", "11101110"][rate % 4]
    else:
        pat = "11111110" if (rate // 4 == 0 and not attack) else ["10101010", "11101010", "11101110", "11111110"][rate % 4]
    step = 0 if rate // 2 == 0 else int(pat[7 - c])
    return (c % 2, step, rate, 1 if c % 2 != cnt_in else 0)

# ============================================================== candidates (Verilog + model)
def mod_(ports, body): return "module TopModule(" + ", ".join(ports) + ");\n" + body + "endmodule\n"

SC_P = ["input [7:0] scancode_in", "output reg [7:0] scancode_out"]
def sc_v(tab, dflt=0):
    rows = "".join(f"      8'h{k:02X}: scancode_out = 8'h{v:02X};\n" for k, v in sorted(tab.items()))
    return mod_(SC_P, "  always @(*) begin\n    case (scancode_in)\n" + rows + f"      default: scancode_out = 8'h{dflt:02X};\n    endcase\n  end\n")
def swap(t, a, b):
    t = dict(t); t[a], t[b] = t[b], t[a]; return t
SC_W1 = swap(SCAN, 0x1C, 0x32)
SC_W3 = dict(SCAN); SC_W3[0x12] = 0x36
OE_P = ["input [15:0] req", "output [3:0] gnt"]
def oe_v(kind="or"):
    if kind == "or":
        terms = [" | ".join(f"req[{i}]" for i in range(16) if (i >> b) & 1) for b in range(4)]
        return mod_(OE_P, "".join(f"  assign gnt[{b}] = {t};\n" for b, t in enumerate(terms)))
    if kind == "xor":
        terms = [" ^ ".join(f"req[{i}]" for i in range(16) if (i >> b) & 1) for b in range(4)]
        return mod_(OE_P, "".join(f"  assign gnt[{b}] = {t};\n" for b, t in enumerate(terms)))
    chain = "".join(f"    {'if' if n == 0 else 'else if'} (req[{i}]) g = 4'd{i};\n"
                    for n, i in enumerate(range(16) if kind == "lowest" else range(15, -1, -1)))
    return mod_(["input [15:0] req", "output reg [3:0] gnt"],
                "  reg [3:0] g;\n  always @(*) begin\n    g = 4'd0;\n" + chain + "    gnt = g;\n  end\n")
def oe_m(kind="or"):
    def f(req):
        idx = [i for i in range(16) if bit(req, i)]
        if not idx: return (0,)
        if kind == "or": return ref_oh_encode(req)
        if kind == "xor":
            g = 0
            for i in idx: g ^= i
            return (g,)
        return (idx[0] if kind == "lowest" else idx[-1],)
    return f
DS_P = ["input [24:0] A_DI", "input [24:0] B_DI", "input Div_enable_SI", "input Div_start_dly_SI", "input Sqrt_enable_SI",
        "input [1:0] D_DI", "output [1:0] D_DO", "output [24:0] Sum_DO", "output Carry_out_DO"]
def ds_v(div_prio=True, d1_inv=True, carry_cin=True):
    c = "(Div_enable_SI ? 1'b0 : (Sqrt_enable_SI & (D_DI[1] | D_DI[0])))" if div_prio else "(Sqrt_enable_SI & (D_DI[1] | D_DI[0]))"
    d1 = "~(D_DI[1] ^ D_DI[0])" if d1_inv else "(D_DI[1] ^ D_DI[0])"
    body = f"  wire c = {c};\n  assign D_DO[0] = ~D_DI[0];\n  assign D_DO[1] = {d1};\n"
    if carry_cin:
        body += "  wire [25:0] s = {1'b0, A_DI} + {1'b0, B_DI} + {25'd0, c};\n  assign Sum_DO = s[24:0];\n  assign Carry_out_DO = s[25];\n"
    else:
        body += ("  wire [25:0] s = {1'b0, A_DI} + {1'b0, B_DI} + {25'd0, c};\n  wire [25:0] s0 = {1'b0, A_DI} + {1'b0, B_DI};\n"
                 "  assign Sum_DO = s0[24:0];\n  assign Carry_out_DO = s[25];\n")
    return mod_(DS_P, body)
def ds_m(div_prio=True, d1_inv=True, carry_cin=True):
    def f(A, B, de, sd, se, D):
        d0, d1 = bit(D, 0), bit(D, 1)
        c = (0 if de else se & (d1 | d0)) if div_prio else se & (d1 | d0)
        dd1 = (1 - (d1 ^ d0)) if d1_inv else (d1 ^ d0)
        s = A + B + c
        sm = s & mask(25) if carry_cin else (A + B) & mask(25)
        return ((1 - d0) | (dd1 << 1), sm, (s >> 25) & 1)
    return f
PD_P = ["input [31:0] ipack_pred_inst0", "input ipack_pred_inst0_vld", "input [15:0] ipack_pred_inst1", "input ipack_pred_inst1_vld",
        "output pred_br_vld0", "output pred_br_vld1", "output pred_br_vld1_raw", "output [39:0] pred_imm0", "output [39:0] pred_imm1",
        "output pred_inst0_32", "output pred_jmp_vld0", "output pred_jmp_vld1", "output pred_link_vld0", "output pred_link_vld1",
        "output pred_ret_vld0", "output pred_ret_vld1"]
def pd_v(bsext=True, ret_rd_check=True, raw_gated=False, cj_swap=False):
    a, b = "ipack_pred_inst0", "ipack_pred_inst1"
    bimm = "{{28{a[31]}}, a[7], a[30:25], a[11:8], 1'b0}" if bsext else "{28'd0, a[7], a[30:25], a[11:8], 1'b0}"
    rdc = " && a[11:7] != 5'd1" if ret_rd_check else ""
    s = (f"  wire [31:0] a = {a};\n  wire [15:0] b = {b};\n"
         "  wire bt = a[6:0] == 7'b1100011;\n  wire jt = a[6:0] == 7'b1101111;\n"
         f"  wire jr = a[6:0] == 7'b1100111 && a[19:15] == 5'd1{rdc};\n"
         "  wire jl = jt && a[11:7] == 5'd1;\n  wire jlr = a[6:0] == 7'b1100111 && a[11:7] == 5'd1;\n"
         f"  wire [39:0] ib = {bimm};\n"
         "  wire [39:0] ij = {{20{a[31]}}, a[19:12], a[20], a[30:21], 1'b0};\n"
         "  wire cb0 = ({a[15:13], a[1:0]} == 5'b11001) || ({a[15:13], a[1:0]} == 5'b11101);\n"
         "  wire cj0 = {a[15:13], a[1:0]} == 5'b10101;\n"
         "  wire cjr0 = a[6:0] == 7'b0000010 && a[15:12] == 4'b1000 && a[11:7] == 5'd1;\n"
         "  wire cjl0 = cj0 && !a[15];\n  wire cjlr0 = a[6:0] == 7'b0000010 && a[15:12] == 4'b1001 && a[11:7] != 5'd0;\n"
         "  wire [39:0] icb0 = {{32{a[12]}}, a[6:5], a[2], a[11:10], a[4:3], 1'b0};\n"
         + ("  wire [39:0] icj0 = {{29{a[12]}}, a[8], a[10:9], a[7], a[6], a[2], a[11], a[5:3], 1'b0};\n" if cj_swap else
            "  wire [39:0] icj0 = {{29{a[12]}}, a[8], a[10:9], a[6], a[7], a[2], a[11], a[5:3], 1'b0};\n") +
         "  wire bt1 = b[6:0] == 7'b1100011;\n"
         "  wire cb1 = ({b[15:13], b[1:0]} == 5'b11001) || ({b[15:13], b[1:0]} == 5'b11101);\n"
         "  wire cj1 = {b[15:13], b[1:0]} == 5'b10101;\n"
         "  wire cjr1 = b[6:0] == 7'b0000010 && b[15:12] == 4'b1000 && b[11:7] == 5'd1;\n"
         "  wire cjl1 = cj1 && !b[15];\n  wire cjlr1 = b[6:0] == 7'b0000010 && b[15:12] == 4'b1001 && b[11:7] != 5'd0;\n"
         "  wire [39:0] icb1 = {{32{b[12]}}, b[6:5], b[2], b[11:10], b[4:3], 1'b0};\n"
         + ("  wire [39:0] icj1 = {{29{b[12]}}, b[8], b[10:9], b[7], b[6], b[2], b[11], b[5:3], 1'b0};\n" if cj_swap else
            "  wire [39:0] icj1 = {{29{b[12]}}, b[8], b[10:9], b[6], b[7], b[2], b[11], b[5:3], 1'b0};\n") +
         "  wire v0 = ipack_pred_inst0_vld;\n  wire v1 = ipack_pred_inst1_vld;\n"
         "  assign pred_imm0 = (bt ? ib : 40'd0) | (jt ? ij : 40'd0) | (cb0 ? icb0 : 40'd0) | (cj0 ? icj0 : 40'd0);\n"
         "  assign pred_imm1 = (cb1 ? icb1 : 40'd0) | (cj1 ? icj1 : 40'd0);\n"
         "  assign pred_br_vld0 = v0 && (bt || cb0);\n  assign pred_jmp_vld0 = v0 && (jt || cj0);\n"
         "  assign pred_link_vld0 = v0 && (jl || jlr || cjl0 || cjlr0);\n  assign pred_ret_vld0 = v0 && (jr || cjr0);\n"
         "  assign pred_inst0_32 = a[1:0] == 2'b11;\n"
         + ("  assign pred_br_vld1_raw = v1 && (bt1 || cb1);\n" if raw_gated else "  assign pred_br_vld1_raw = bt1 || cb1;\n") +
         "  assign pred_br_vld1 = v1 && (bt1 || cb1);\n  assign pred_jmp_vld1 = v1 && cj1;\n"
         "  assign pred_link_vld1 = v1 && (cjl1 || cjlr1);\n  assign pred_ret_vld1 = v1 && cjr1;\n")
    return mod_(PD_P, s)
def _swap67(x): return (x & ~0xC0) | (bit(x, 6) << 7) | (bit(x, 7) << 6)
def pd_m(bsext=True, ret_rd_check=True, raw_gated=False, cj_swap=False):
    def f(A, v0, B, v1):
        o = list(ref_predecd(A, v0, B, v1))
        if cj_swap:
            cj = lambda X: (((X >> 13) & 7) << 2 | (X & 3)) == 0b10101
            if cj(A): o[3] = _swap67(o[3])
            if cj(B): o[4] = _swap67(o[4])
        if not bsext and (A & 0x7F) == 0b1100011:
            o[3] &= mask(12)
        if not ret_rd_check and v0 and (A & 0x7F) == 0b1100111 and ((A >> 15) & 31) == 1 and ((A >> 7) & 31) == 1:
            o[10] = 1
        if raw_gated:
            o[2] = o[2] & v1
        return tuple(o)
    return f
XT_P = ["input [11:0] xtoh_sh_cnt", "input [51:0] xtoh_sh_src", "output reg [10:0] xtoh_sh_f_v", "output reg [53:0] xtoh_sh_f_x"]
def xt_v(fe7_lead=True, dflt_bit51=True, fx_off=0, fv_lead=True):
    rows = ""
    for k in range(10):
        n = 9 - k
        fv = (f"{{{11 - n}'d{1 if fv_lead else 0}, xtoh_sh_src[51:{52 - n}]}}" if n else ("11'd1" if fv_lead else "11'd0"))
        z = 2 + n - fx_off
        fx = f"{{{fx_off}'b0, xtoh_sh_src[{51 - n}:0], {z}'b0}}" if fx_off else f"{{xtoh_sh_src[{51 - n}:0], {z}'b0}}"
        rows += f"      12'h{0xFF1 - k:03X}: begin xtoh_sh_f_v = {fv}; xtoh_sh_f_x = {fx}; end\n"
    rows += ("      12'hFE7: begin xtoh_sh_f_v = 11'd0; xtoh_sh_f_x = " + ("{1'b1, xtoh_sh_src, 1'b0}" if fe7_lead else "{1'b0, xtoh_sh_src, 1'b0}") + "; end\n"
             "      12'hFE6: begin xtoh_sh_f_v = 11'd0; xtoh_sh_f_x = {2'b01, xtoh_sh_src}; end\n"
             "      default: begin xtoh_sh_f_v = 11'd0; xtoh_sh_f_x = " + ("{3'b001, 51'd0}" if dflt_bit51 else "54'd0") + "; end\n")
    return mod_(XT_P, "  always @(*) begin\n    case (xtoh_sh_cnt)\n" + rows + "    endcase\n  end\n")
def xt_m(fe7_lead=True, dflt_bit51=True, fx_off=0, fv_lead=True):
    def f(cnt, src):
        fv, fx = ref_xtoh(cnt, src)
        if 0xFE8 <= cnt <= 0xFF1 and not fv_lead:
            fv &= ~(1 << (9 - (0xFF1 - cnt)))
        if 0xFE8 <= cnt <= 0xFF1 and fx_off:
            n = 9 - (0xFF1 - cnt)
            fx = ((src & mask(52 - n)) << (2 + n - fx_off)) & mask(54)
        if cnt == 0xFE7 and not fe7_lead: fx &= mask(53)
        if not (0xFE6 <= cnt <= 0xFF1) and not dflt_bit51: fx = 0
        return (fv, fx)
    return f
PM_P = ["input [6:0] kc_I", "input [5:0] kf_I", "input [8:0] mod_I", "input add", "output [12:0] kcex"]
def pm_v(adjust=True, satval="13'h1FBF", add_fix=True):
    k = ("  wire [7:0] t = {1'b0, kc_I} + 8'd1;\n  wire adj = kc_I[1:0] == 2'b11;\n"
         "  wire [6:0] K = adj ? t[6:0] : kc_I;\n  wire o = adj ? t[7] : 1'b0;\n") if adjust else \
        "  wire [6:0] K = kc_I;\n  wire o = 1'b0;\n"
    s = (k + "  wire [3:0] g = K[3:0];\n"
         "  wire g1 = (g == 4'd1) || (g == 4'd5) || (g == 4'd9) || (g == 4'd13);\n"
         "  wire g2 = (g == 4'd2) || (g == 4'd6) || (g == 4'd10) || (g == 4'd14);\n"
         "  wire [9:0] L = {1'b0, mod_I} + {4'd0, kf_I};\n"
         "  wire [1:0] e = g1 ? (L >= 10'd384 ? 2'd2 : L >= 10'd192 ? 2'd1 : 2'd0) :\n"
         "                 g2 ? (L >= 10'd512 ? 2'd3 : L >= 10'd320 ? 2'd2 : L >= 10'd128 ? 2'd1 : 2'd0) :\n"
         "                      (L >= 10'd448 ? 2'd2 : L >= 10'd256 ? 2'd1 : 2'd0);\n"
         "  wire [13:0] P = {1'b0, K, kf_I} + {6'd0, e, 6'd0} + {5'd0, mod_I};\n"
         + ("  wire [13:0] Q = (P[7:6] == 2'b11) ? P + 14'd64 : P;\n" if add_fix else "  wire [13:0] Q = P;\n") +
         "  wire signed [9:0] M = {1'b0, mod_I} - {4'd0, kf_I};\n"
         "  wire [1:0] f = g1 ? (M >= 10'sd321 ? 2'd2 : M >= 10'sd129 ? 2'd1 : 2'd0) :\n"
         "                 g2 ? (M >= 10'sd385 ? 2'd2 : M >= 10'sd193 ? 2'd1 : 2'd0) :\n"
         "                      (M >= 10'sd449 ? 2'd3 : M >= 10'sd257 ? 2'd2 : M >= 10'sd65 ? 2'd1 : 2'd0);\n"
         "  wire [13:0] R = {1'b0, K, kf_I} - {6'd0, f, 6'd0} - {5'd0, mod_I};\n"
         "  wire [13:0] T = (R[7:6] == 2'b11) ? R - 14'd64 : R;\n"
         f"  assign kcex = add ? ((Q[13] | o) ? {satval} : Q[12:0]) : (o ? {satval} : (T[13] ? 13'd0 : T[12:0]));\n")
    return mod_(PM_P, s)
def pm_m(adjust=True, sat=SAT, add_fix=True):
    def f(kc, kf, mod, add):
        if not adjust and kc & 3 == 3:
            # reference with the adjustment removed: K = kc, o = 0
            r = _pm_core(kc, 0, kf, mod, add, add_fix)
        else:
            if kc & 3 == 3:
                t = kc + 1; r = _pm_core(t & 0x7F, (t >> 7) & 1, kf, mod, add, add_fix)
            else:
                r = _pm_core(kc, 0, kf, mod, add, add_fix)
        return (sat if r is None else r,)
    return f
def _pm_core(K, o, kf, mod, add, add_fix):
    lo = K & 15
    if add:
        lim = mod + kf
        e = (2 if lim >= 384 else 1 if lim >= 192 else 0) if lo in (1, 5, 9, 13) else \
            (3 if lim >= 512 else 2 if lim >= 320 else 1 if lim >= 128 else 0) if lo in (2, 6, 10, 14) else \
            (2 if lim >= 448 else 1 if lim >= 256 else 0)
        P = ((K << 6) + kf + (e << 6) + mod) & 0x3FFF
        Q = (P + 64) & 0x3FFF if (add_fix and (P >> 6) & 3 == 3) else P
        return None if (bit(Q, 13) or o) else Q & 0x1FFF
    M = mod - kf
    fc = (2 if M >= 321 else 1 if M >= 129 else 0) if lo in (1, 5, 9, 13) else \
         (2 if M >= 385 else 1 if M >= 193 else 0) if lo in (2, 6, 10, 14) else \
         (3 if M >= 449 else 2 if M >= 257 else 1 if M >= 65 else 0)
    R = ((K << 6) + kf - (fc << 6) - mod) & 0x3FFF
    T = (R - 64) & 0x3FFF if (R >> 6) & 3 == 3 else R
    if o: return None
    return 0 if bit(T, 13) else T & 0x1FFF
ES_P = ["input attack", "input [4:0] base_rate", "input [4:0] keycode", "input [14:0] eg_cnt", "input cnt_in", "input [1:0] ks",
        "output cnt_lsb", "output step", "output [5:0] rate", "output sum_up"]
def es_v(ks_rev=False, attack_inc=True, step_gate=True):
    sh = ["keycode[4:3]", "keycode[4:2]", "keycode[4:1]", "keycode"]
    if ks_rev: sh = sh[::-1]
    s = ("  wire [6:0] p = (base_rate == 5'd0) ? 7'd0 :\n"
         f"                 (ks == 2'd3) ? {{base_rate, 1'b0}} + {{2'd0, {sh[3]}}} :\n" if sh[3] == "keycode[4:3]" else "")
    pre = {"keycode": "{2'b0, keycode}", "keycode[4:1]": "{3'b0, keycode[4:1]}", "keycode[4:2]": "{4'b0, keycode[4:2]}",
           "keycode[4:3]": "{5'b0, keycode[4:3]}"}
    s = ("  wire [6:0] p = (base_rate == 5'd0) ? 7'd0 :\n"
         f"                 (ks == 2'd3) ? {{1'b0, base_rate, 1'b0}} + {pre[sh[3]]} :\n"
         f"                 (ks == 2'd2) ? {{1'b0, base_rate, 1'b0}} + {pre[sh[2]]} :\n"
         f"                 (ks == 2'd1) ? {{1'b0, base_rate, 1'b0}} + {pre[sh[1]]} :\n"
         f"                                {{1'b0, base_rate, 1'b0}} + {pre[sh[0]]};\n"
         "  assign rate = p[6] ? 6'd63 : p[5:0];\n"
         + ("  wire [4:0] m = attack ? {1'b0, rate[5:2]} + 5'd1 : {1'b0, rate[5:2]};\n" if attack_inc else
            "  wire [4:0] m = {1'b0, rate[5:2]};\n") +
         "  reg [2:0] c;\n  always @(*) begin\n    case (m)\n" +
         "".join(f"      5'd{i}: c = eg_cnt[{14 - i}:{12 - i}];\n" for i in range(12)) +
         "      default: c = eg_cnt[2:0];\n    endcase\n  end\n"
         "  reg [7:0] pat;\n  always @(*) begin\n"
         "    if (rate[5:4] == 2'b11) begin\n"
         "      if (rate[5:2] == 4'hF && attack) pat = 8'b11111111;\n"
         "      else if (rate[1:0] == 2'd0) pat = 8'b00000000;\n      else if (rate[1:0] == 2'd1) pat = 8'b10001000;\n"
         "      else if (rate[1:0] == 2'd2) pat = 8'b10101010;\n      else pat = 8'b11101110;\n"
         "    end else begin\n"
         "      if (rate[5:2] == 4'd0 && !attack) pat = 8'b11111110;\n"
         "      else if (rate[1:0] == 2'd0) pat = 8'b10101010;\n      else if (rate[1:0] == 2'd1) pat = 8'b11101010;\n"
         "      else if (rate[1:0] == 2'd2) pat = 8'b11101110;\n      else pat = 8'b11111110;\n"
         "    end\n  end\n"
         + ("  assign step = (rate[5:1] == 5'd0) ? 1'b0 : pat[c];\n" if step_gate else "  assign step = pat[c];\n") +
         "  assign cnt_lsb = c[0];\n  assign sum_up = c[0] != cnt_in;\n")
    return mod_(ES_P, s)
def es_m(ks_rev=False, attack_inc=True, step_gate=True):
    def f(attack, base_rate, keycode, eg_cnt, cnt_in, ks):
        kk = (3 - ks) if ks_rev else ks
        pre = 0 if base_rate == 0 else (base_rate << 1) + (keycode >> (3 - kk))
        rate = 63 if bit(pre, 6) else pre & 63
        m = ((rate >> 2) + 1) if (attack and attack_inc) else rate >> 2
        c = (eg_cnt >> (12 - m)) & 7 if m <= 11 else eg_cnt & 7
        if rate >> 4 == 3:
            idx = 0xFF if (rate >> 2 == 15 and attack) else [0x00, 0x88, 0xAA, 0xEE][rate & 3]
        else:
            idx = 0xFE if (rate >> 2 == 0 and not attack) else [0xAA, 0xEA, 0xEE, 0xFE][rate & 3]
        step = bit(idx, c) if (not step_gate or (rate >> 1)) else 0
        return (c & 1, step, rate, int((c & 1) != cnt_in))
    return f

CAND = {
 "j80_scancode_translator": [
  ("P1", "correct", "semantic_rewrite", "the table as a case statement", sc_v(SCAN), lambda x: (SCAN.get(x, 0),)),
  ("W1", "wrong", "two_entries_swapped", "entries 1C and 32 swapped", sc_v(SC_W1), lambda x: (SC_W1.get(x, 0),)),
  ("W2", "wrong", "default_value", "unlisted inputs give FF instead of 00", sc_v(SCAN, 0xFF), lambda x: (SCAN.get(x, 0xFF),)),
  ("W3", "wrong", "one_entry_wrong", "entry 12 gives 36 instead of 2A", sc_v(SC_W3), lambda x: (SC_W3.get(x, 0),)),
 ],
 "hazard3_onehot_encode": [
  ("P1", "correct", "semantic_rewrite", "each output bit as an OR of request bits", oe_v("or"), oe_m("or")),
  ("W1", "wrong", "lowest_priority", "index of the lowest set bit instead of the OR", oe_v("lowest"), oe_m("lowest")),
  ("W2", "wrong", "highest_priority", "index of the highest set bit instead of the OR", oe_v("highest"), oe_m("highest")),
  ("W3", "wrong", "xor_instead_of_or", "position numbers XORed instead of ORed", oe_v("xor"), oe_m("xor")),
 ],
 "pulp_divsqrt_iteration": [
  ("P1", "correct", "semantic_rewrite", "a 26-bit sum and explicit digit logic", ds_v(), ds_m()),
  ("W1", "wrong", "divide_not_priority", "the carry-in ignores Div_enable_SI", ds_v(div_prio=False), ds_m(div_prio=False)),
  ("W2", "wrong", "digit_not_inverted", "D_DO[1] = D_DI[1] XOR D_DI[0] (not inverted)", ds_v(d1_inv=False), ds_m(d1_inv=False)),
  ("W3", "wrong", "sum_without_cin", "Sum_DO leaves out the carry-in", ds_v(carry_cin=False), ds_m(carry_cin=False)),
 ],
 "c906_ifu_pre_decd": [
  ("P1", "correct", "semantic_rewrite", "named conditions and immediates", pd_v(), pd_m()),
  ("W1", "wrong", "branch_imm_zero_extended", "the 32-bit branch immediate is zero-extended", pd_v(bsext=False), pd_m(bsext=False)),
  ("W2", "wrong", "cj_imm_bits_swapped", "the compressed-jump immediate takes X[7] and X[6] in swapped places", pd_v(cj_swap=True), pd_m(cj_swap=True)),
  ("W3", "wrong", "raw_gated", "pred_br_vld1_raw is gated by the valid bit", pd_v(raw_gated=True), pd_m(raw_gated=True)),
 ],
 "c906_fcnvt_xtoh_sh": [
  ("P1", "correct", "semantic_rewrite", "a case statement over the twelve counts", xt_v(), xt_m()),
  ("W1", "wrong", "fv_leading_one", "for FF1..FE8 xtoh_sh_f_v leaves out the leading 2^n", xt_v(fv_lead=False), xt_m(fv_lead=False)),
  ("W2", "wrong", "default_zero", "other counts give xtoh_sh_f_x = 0", xt_v(dflt_bit51=False), xt_m(dflt_bit51=False)),
  ("W3", "wrong", "shift_one_short", "for FF1..FE8 the trailing zeros are one fewer", xt_v(fx_off=1), xt_m(fx_off=1)),
 ],
 "jt51_pm": [
  ("P1", "correct", "semantic_rewrite", "both paths written with wires", pm_v(), pm_m()),
  ("W1", "wrong", "no_keycode_adjust", "kc_I with low bits 11 is not incremented", pm_v(adjust=False), pm_m(adjust=False)),
  ("W2", "wrong", "saturation_value", "the saturated result is 1FFF instead of 1FBF", pm_v(satval="13'h1FFF"), pm_m(sat=0x1FFF)),
  ("W3", "wrong", "add_correction_missing", "the +64 correction on the adding path is left out", pm_v(add_fix=False), pm_m(add_fix=False)),
 ],
 "jt12_eg_step": [
  ("P1", "correct", "semantic_rewrite", "rate, selector, field and pattern written out", es_v(), es_m()),
  ("W1", "wrong", "ks_reversed", "the keycode scaling uses ks in reverse order", es_v(ks_rev=True), es_m(ks_rev=True)),
  ("W2", "wrong", "attack_no_increment", "attack does not add 1 to the selector", es_v(attack_inc=False), es_m(attack_inc=False)),
  ("W3", "wrong", "step_not_gated", "step is not forced to 0 when rate[5:1] = 0", es_v(step_gate=False), es_m(step_gate=False)),
 ],
}
IFACE = {
 "j80_scancode_translator": [("scancode_in", "input", 8), ("scancode_out", "output", 8)],
 "hazard3_onehot_encode": [("req", "input", 16), ("gnt", "output", 4)],
 "pulp_divsqrt_iteration": [("A_DI", "input", 25), ("B_DI", "input", 25), ("Div_enable_SI", "input", 1), ("Div_start_dly_SI", "input", 1),
                            ("Sqrt_enable_SI", "input", 1), ("D_DI", "input", 2), ("D_DO", "output", 2), ("Sum_DO", "output", 25),
                            ("Carry_out_DO", "output", 1)],
 "c906_ifu_pre_decd": [("ipack_pred_inst0", "input", 32), ("ipack_pred_inst0_vld", "input", 1), ("ipack_pred_inst1", "input", 16),
                       ("ipack_pred_inst1_vld", "input", 1), ("pred_br_vld0", "output", 1), ("pred_br_vld1", "output", 1),
                       ("pred_br_vld1_raw", "output", 1), ("pred_imm0", "output", 40), ("pred_imm1", "output", 40),
                       ("pred_inst0_32", "output", 1), ("pred_jmp_vld0", "output", 1), ("pred_jmp_vld1", "output", 1),
                       ("pred_link_vld0", "output", 1), ("pred_link_vld1", "output", 1), ("pred_ret_vld0", "output", 1),
                       ("pred_ret_vld1", "output", 1)],
 "c906_fcnvt_xtoh_sh": [("xtoh_sh_cnt", "input", 12), ("xtoh_sh_src", "input", 52), ("xtoh_sh_f_v", "output", 11), ("xtoh_sh_f_x", "output", 54)],
 "jt51_pm": [("kc_I", "input", 7), ("kf_I", "input", 6), ("mod_I", "input", 9), ("add", "input", 1), ("kcex", "output", 13)],
 "jt12_eg_step": [("attack", "input", 1), ("base_rate", "input", 5), ("keycode", "input", 5), ("eg_cnt", "input", 15), ("cnt_in", "input", 1),
                  ("ks", "input", 2), ("cnt_lsb", "output", 1), ("step", "output", 1), ("rate", "output", 6), ("sum_up", "output", 1)],
}
REF = {"j80_scancode_translator": ref_scan, "hazard3_onehot_encode": ref_oh_encode, "pulp_divsqrt_iteration": ref_divsqrt,
       "c906_ifu_pre_decd": ref_predecd, "c906_fcnvt_xtoh_sh": ref_xtoh, "jt51_pm": ref_pm, "jt12_eg_step": ref_egstep}
DES = {"j80_scancode_translator": dm_scan, "hazard3_onehot_encode": dm_oh_encode, "pulp_divsqrt_iteration": dm_divsqrt,
       "c906_ifu_pre_decd": dm_predecd, "c906_fcnvt_xtoh_sh": dm_xtoh, "jt51_pm": dm_pm, "jt12_eg_step": dm_egstep}
SCOPE = {
 "j80_scancode_translator": ["complete table in hex", "explicit otherwise (00)"],
 "hazard3_onehot_encode": ["OR of positions stated, incl. all-zero input", "multi-bit case stated explicitly (no priority)"],
 "pulp_divsqrt_iteration": ["both digit outputs", "carry-in for all three enable cases", "exact 26-bit sum", "unused input named"],
 "c906_ifu_pre_decd": ["every condition with all fields", "four immediates bit-exact", "every output incl. ungated ones"],
 "c906_fcnvt_xtoh_sh": ["counts FF1..FE8 by formula", "FE7 and FE6", "explicit otherwise"],
 "jt51_pm": ["key-code adjustment incl. overflow", "e and f for all three g classes", "both paths, wrap and saturation"],
 "jt12_eg_step": ["rate for base_rate = 0 and every ks", "selector incl. attack", "field for m 0..11 and >= 12",
                  "both pattern tables incl. special cases", "step gating; cnt_lsb; sum_up"],
}

def universe(tid):
    ws = [w for _, d, w in IFACE[tid] if d == "input"]
    nb = sum(ws)
    if nb <= 17:
        for v in range(1 << nb):
            vals, sh = [], nb
            for w in ws:
                sh -= w; vals.append((v >> sh) & mask(w))
            yield vals
        return
    rng = random.Random(20261025)
    for _ in range(100000):
        yield [rng.getrandbits(w) for w in ws]
    if tid == "c906_ifu_pre_decd":                 # every opcode family the rules look at
        for _ in range(20000):
            A = rng.getrandbits(32); B = rng.getrandbits(16)
            op = rng.choice([0b1100011, 0b1101111, 0b1100111, 0b0000010])
            A = (A & ~0x7F) | op
            if rng.random() < 0.5: A = (A & ~(31 << 15)) | (1 << 15)
            if rng.random() < 0.5: A = (A & ~(31 << 7)) | (rng.choice([0, 1]) << 7)
            if rng.random() < 0.5: A = (A & ~(15 << 12)) | (rng.choice([8, 9]) << 12)
            c = rng.choice([0b11001, 0b11101, 0b10101])
            if rng.random() < 0.5: A = (A & ~0xE003) | ((c >> 2) << 13) | (c & 3)
            if rng.random() < 0.5: B = (B & ~0xE003) | ((c >> 2) << 13) | (c & 3)
            if rng.random() < 0.3: B = (B & ~0x7F) | rng.choice([0b1100011, 0b0000010])
            if rng.random() < 0.3: B = (B & ~(15 << 12)) | (rng.choice([8, 9]) << 12)
            if rng.random() < 0.3: B = (B & ~(31 << 7)) | (rng.choice([0, 1]) << 7)
            yield [A, rng.getrandbits(1), B, rng.getrandbits(1)]
    if tid == "c906_fcnvt_xtoh_sh":
        for cnt in range(0xFE0, 0xFF8):
            for _ in range(500):
                yield [cnt, rng.getrandbits(52)]
    if tid == "pulp_divsqrt_iteration":            # carry boundary: A + B = 2^25 - 1 with each carry-in case
        for _ in range(2000):
            A = rng.getrandbits(25)
            for de in range(2):
                for se in range(2):
                    for D in range(4):
                        yield [A, mask(25) - A, de, rng.getrandbits(1), se, D]
    if tid == "jt51_pm":
        pass                                       # 2^23 inputs: random sample plus every kc_I/add with edge values
    if tid == "jt12_eg_step":
        for a in range(2):
            for br in range(32):
                for kc in range(32):
                    for ks in range(4):
                        yield [a, br, kc, rng.getrandbits(15), rng.getrandbits(1), ks]
    if tid == "jt51_pm":
        for kc in range(128):
            for add in range(2):
                for kf in (0, 1, 31, 62, 63):
                    for mod in (0, 1, 64, 127, 128, 191, 192, 255, 256, 320, 384, 448, 449, 511):
                        yield [kc, kf, mod, add]

def check():
    rep = {}
    for tid in IFACE:
        uni = list(universe(tid))
        dis = sum(1 for v in uni if tuple(REF[tid](*v)) != tuple(DES[tid](*v)))
        cands = {}
        for cid, exp, kind, desc, code, model in CAND[tid]:
            n = sum(1 for v in uni if tuple(model(*v)) != tuple(REF[tid](*v)))
            cands[cid] = {"expect": exp, "distinguishing_inputs": n}
            assert (n == 0) == (exp == "correct"), (tid, cid, n)
        rep[tid] = {"inputs_checked": len(uni), "exhaustive": sum(w for _, d, w in IFACE[tid] if d == "input") <= 17,
                    "description_vs_reference_disagreements": dis, "candidates": cands}
        assert dis == 0, (tid, dis)
    return rep

if __name__ == "__main__":
    r = check()
    print(json.dumps(r, indent=1))
    if "--repo" in sys.argv:
        import build_r5
        build_r5.main(sys.modules[__name__], r)
