"""Rolling pool wave 1 (D-106): 8 single-file tasks from 5 new repositories (audit r4).
Reference models are transcribed from the pinned SOURCE; description models are written from the
DESCRIPTION TEXT only. Runs standalone (model checks) or, on the device with --repo, also computes v5
vector exposure and writes task specs (never overwriting a different spec)."""
import json, hashlib, pathlib, random, sys

def mask(n): return (1 << n) - 1
def bit(x, i): return (x >> i) & 1
def sext(x, n): return x - (1 << n) if x >> (n - 1) else x

# ============================================================== reference models (from source)
POW2 = [16, 17, 19, 20, 22, 24, 26, 29]
def ref_pg_dt(block, fnum, detune):                       # jt12_pg_dt.v
    f97 = (fnum >> 7) & 7
    kc = (block << 2) | (bit(fnum, 10) << 1) | (int(f97 != 0) if bit(fnum, 10) else int(f97 == 7))
    d = detune & 3
    kf = {0: kc, 1: kc - 4, 2: kc + 4, 3: kc + 8}[d] & 63
    pow2 = POW2[kf & 7]
    lim = [0, 8, 16, 22][d]
    hi = kf >> 3
    unl = {0: pow2 >> 4, 1: pow2 >> 3, 2: pow2 >> 2, 3: pow2 >> 1, 4: pow2, 5: (pow2 << 1) & 63}.get(hi, 0)
    lmt = lim if unl > lim else unl & 31
    sg = lmt if not bit(detune, 2) else ((~lmt & 63) + 1) & 63
    return (kc, sg)

def ref_eg_final(lfo, amsen, ams, tl, eg, ssg):           # jt12_eg_final.v
    aminv = (~lfo & 63) if bit(lfo, 6) else lfo & 63
    am = {(1, 1): aminv >> 2, (1, 2): aminv, (1, 3): aminv << 1}.get((amsen, ams), 0)
    pre = ((0x200 - eg) & 0x3FF) if ssg else eg
    s = ((tl << 3) + pre) & 0xFFF
    s2 = (s + am) & 0xFFF
    return (s2 & 0x3FF if (s2 >> 10) == 0 else 0x3FF,)

def ref_pg_inc(block, fnum, pm):                           # jt12_pg_inc.v
    fm = ((fnum << 1) + (pm | (0xE00 if bit(pm, 8) else 0))) & 0xFFF
    return (((fm >> (2 - block)) if block < 2 else (fm << (block - 2))) & 0x1FFFF,)

def ref_lin2exp(lin):                                     # jt51_lin2exp.v (casez on lin[15:9])
    top = lin >> 9
    pats = [("10?????", 7, 6), ("110????", 6, 5), ("1110???", 5, 4), ("11110??", 4, 3), ("111110?", 3, 2),
            ("1111110", 2, 1), ("1111111", 1, 0), ("01?????", 7, 6), ("001????", 6, 5), ("0001???", 5, 4),
            ("00001??", 4, 3), ("000001?", 3, 2), ("0000001", 2, 1), ("0000000", 1, 0)]
    b = format(top, "07b")
    for p, e, sh in pats:
        if all(pc in "?" or pc == bc for pc, bc in zip(p, b)):
            return ((lin >> sh) & 0x3FF, e)
    return (lin & 0x3FF, 1)

def ref_crc16(crc, data):                                 # usbh_crc16.v: per-bit XOR equations, cross-checked
    c = crc ^ data                                        # against the reflected update (crcchk.py, 2,000 cases)
    for _ in range(8):
        c = (c >> 1) ^ (0xA001 if c & 1 else 0)
    return (c,)

def ref_booth(A, code):                                   # booth_code_33_bit.v
    A33 = A & mask(33)
    prod = {0: 0, 1: A33, 2: A33, 3: (A33 << 1) & mask(33), 4: ((~A33 & mask(32)) << 1), 5: ~A33 & mask(33),
            6: ~A33 & mask(33), 7: 0}[code]
    sn = {0: 1, 7: 1}.get(code, (1 - bit(A, 32)) if code in (1, 2, 3) else bit(A, 32))
    h = {4: 2, 5: 1, 6: 1}.get(code, 0)
    return (h, prod, sn)

def ref_plic(ids, prios, req):                            # plic_granu2_arb.v, ID_NUM=7, PRIO_BIT=6 (shipped)
    I = [(ids >> (7 * k)) & 0x7F for k in range(4)]
    P = [(prios >> (6 * k)) & 0x3F for k in range(4)]
    R = [bit(req, k) for k in range(4)]
    s0 = (R[0] and R[1] and P[0] >= P[1]) or (R[0] and not R[1])
    s2 = (R[2] and R[3] and P[2] >= P[3]) or (R[2] and not R[3])
    o01, o23 = R[0] or R[1], R[2] or R[3]
    p01, i01 = (P[0], I[0]) if s0 else (P[1], I[1])
    p23, i23 = (P[2], I[2]) if s2 else (P[3], I[3])
    s01 = (o01 and o23 and p01 >= p23) or (o01 and not o23)
    return ((i01 if s01 else i23), (p01 if s01 else p23), int(o01 or o23))

SERV_IN = [("i_cnt_en", 1), ("i_rdata0", 1), ("i_rdata1", 1), ("i_trap", 1), ("i_mret", 1), ("i_mepc", 1),
           ("i_mtval_pc", 1), ("i_bufreg_q", 1), ("i_bad_pc", 1), ("i_csr_en", 1), ("i_csr_addr", 2), ("i_csr", 1),
           ("i_rd_wen", 1), ("i_rd_waddr", 5), ("i_ctrl_rd", 1), ("i_alu_rd", 1), ("i_rd_alu_en", 1), ("i_csr_rd", 1),
           ("i_rd_csr_en", 1), ("i_mem_rd", 1), ("i_rd_mem_en", 1), ("i_rs1_raddr", 5), ("i_rs2_raddr", 5)]
SERV_OUT = [("o_wreg0", 6), ("o_wreg1", 6), ("o_wen0", 1), ("o_wen1", 1), ("o_wdata0", 1), ("o_wdata1", 1),
            ("o_rreg0", 6), ("o_rreg1", 6), ("o_csr_pc", 1), ("o_csr", 1), ("o_rs1", 1), ("o_rs2", 1)]
def ref_serv(*v):                                         # serv_rf_if.v, WITH_CSR=1, W=1 (shipped)
    x = dict(zip([n for n, _ in SERV_IN], v))
    rd_wen = x["i_rd_wen"] & int(x["i_rd_waddr"] != 0)
    rd = (x["i_rd_alu_en"] & x["i_alu_rd"]) | (x["i_rd_csr_en"] & x["i_csr_rd"]) | (x["i_rd_mem_en"] & x["i_mem_rd"]) | x["i_ctrl_rd"]
    mtval = x["i_bad_pc"] if x["i_mtval_pc"] else x["i_bufreg_q"]
    t = x["i_trap"]
    wd0 = mtval if t else rd
    wd1 = x["i_mepc"] if t else x["i_csr"]
    wr0 = 0b100011 if t else x["i_rd_waddr"]
    wr1 = 0b100010 if t else (0b1000 << 2) | x["i_csr_addr"]
    we0 = x["i_cnt_en"] & (t | rd_wen)
    we1 = x["i_cnt_en"] & (t | x["i_csr_en"])
    rr0 = x["i_rs1_raddr"]
    sel = 1 - (t | x["i_mret"] | x["i_csr_en"])
    rr1 = ((1 - sel) << 5) | (((x["i_rs2_raddr"] >> 2) & (7 if sel else 0)) << 2) | \
          (t | (x["i_mret"] << 1) | ((3 if x["i_csr_en"] else 0) & x["i_csr_addr"]) | ((3 if sel else 0) & x["i_rs2_raddr"]))
    return (wr0, wr1, we0, we1, wd0, wd1, rr0, rr1, x["i_rdata1"], x["i_rdata1"] & x["i_csr_en"], x["i_rdata0"], x["i_rdata1"])

# ============================================================== descriptions
COMB = "It is purely combinational: the outputs depend only on the current inputs. "
D = {}
D["jt12_pg_detune"] = (
 "This circuit computes the key code and the signed detune amount of an FM-synthesis operator. " + COMB +
 "All values below are unsigned unless stated, and bit 0 is the least significant bit.\n"
 " - keycode (5 bits) = block * 4 + fnum[10] * 2 + k, where k is: when fnum[10] is 1, k = 1 if any of fnum[9], fnum[8], "
 "fnum[7] is 1 and 0 otherwise; when fnum[10] is 0, k = 1 only if fnum[9], fnum[8] and fnum[7] are all 1, and 0 otherwise.\n"
 " - Let d = detune[1:0]. Let kf = keycode + a, taken modulo 64, where a = 0 when d = 0, a = -4 when d = 1, a = +4 when "
 "d = 2, and a = +8 when d = 3.\n"
 " - Let p be chosen by kf mod 8 from this list (index 0 to 7): 16, 17, 19, 20, 22, 24, 26, 29.\n"
 " - Let g = kf / 8 rounded down (0 to 7). The unlimited amount u is: p / 16 when g = 0, p / 8 when g = 1, p / 4 when "
 "g = 2, p / 2 when g = 3 (each division rounded down), p when g = 4, 2 * p when g = 5, and 0 when g is 6 or 7.\n"
 " - The limit L is 0 when d = 0, 8 when d = 1, 16 when d = 2 and 22 when d = 3. The magnitude m is the smaller of u and L.\n"
 " - detune_signed (6 bits) is m when detune[2] is 0, and -m in 6-bit two's complement (that is, (64 - m) mod 64) when "
 "detune[2] is 1.\n"
 f"For example, block = 4, fnum = 400 (hex), detune = 3 (all values here in hex) give keycode = {ref_pg_dt(4, 0x400, 3)[0]:X} "
 f"and detune_signed = {ref_pg_dt(4, 0x400, 3)[1]:X}; block = 7, fnum = 7FF, detune = 7 give keycode = {ref_pg_dt(7, 0x7FF, 7)[0]:X} "
 f"and detune_signed = {ref_pg_dt(7, 0x7FF, 7)[1]:X}.")
D["jt12_eg_final"] = (
 "This circuit computes the final attenuation of an FM-synthesis envelope, including amplitude modulation and total "
 "level. " + COMB + "All values are unsigned; bit 0 is the least significant bit.\n"
 " - Let v = lfo_mod[5:0] when lfo_mod[6] is 0, and v = 63 - lfo_mod[5:0] when lfo_mod[6] is 1.\n"
 " - The modulation amount a is 0 when amsen is 0. When amsen is 1: a = 0 when ams = 00, a = v / 4 rounded down when "
 "ams = 01, a = v when ams = 10, and a = 2 * v when ams = 11 (ams written in binary).\n"
 " - Let e = eg_pure_in when ssg_inv is 0, and e = (512 - eg_pure_in) modulo 1024 when ssg_inv is 1.\n"
 " - Let s = 8 * tl + e + a, computed exactly (no bits dropped).\n"
 " - eg_limited = s when s is less than 1024, and 1023 otherwise.\n"
 f"For example, lfo_mod = 70, amsen = 1, ams = 11 (binary), tl = 10, eg_pure_in = 100, ssg_inv = 0 (other values in hex) give "
 f"eg_limited = {ref_eg_final(0x70, 1, 3, 0x10, 0x100, 0)[0]:X} (hex); tl = 7F with the same other inputs gives "
 f"{ref_eg_final(0x70, 1, 3, 0x7F, 0x100, 0)[0]:X}; eg_pure_in = 300 and ssg_inv = 1 with tl = 0 and amsen = 0 give "
 f"{ref_eg_final(0, 0, 0, 0, 0x300, 1)[0]:X}.")
D["jt12_pg_inc"] = (
 "This circuit computes the phase increment of an FM-synthesis operator from its block (octave), its frequency number and "
 "a signed pitch-modulation offset. " + COMB + "Bit 0 is the least significant bit.\n"
 " - Read pm_offset as a signed 9-bit two's-complement number (-256 to 255); block and fnum are unsigned.\n"
 " - Let t = (2 * fnum + pm_offset) modulo 4096, so t is a 12-bit unsigned value (a negative sum wraps around).\n"
 " - phinc_pure (17 bits) is t / 4 rounded down when block = 0, t / 2 rounded down when block = 1, t when block = 2, and "
 "t multiplied by 2 to the power (block - 2) when block is 3 to 7.\n"
 f"For example (hex values), block = 3, fnum = 400, pm_offset = 0 gives {ref_pg_inc(3, 0x400, 0)[0]:X}; block = 0, fnum = 0, "
 f"pm_offset = 1FF (that is, -1) gives {ref_pg_inc(0, 0, 0x1FF)[0]:X}; block = 7, fnum = 7FF, pm_offset = 0FF gives "
 f"{ref_pg_inc(7, 0x7FF, 0xFF)[0]:X}.")
D["jt51_lin2exp"] = (
 "This circuit converts a 16-bit two's-complement sample into a 10-bit mantissa and a 3-bit exponent. " + COMB +
 "Bit 0 is the least significant bit. Let s = lin[15]. Starting at lin[14] and moving down towards lin[9], count how "
 "many bits in a row are equal to s, stopping at the first bit that differs from s; call the count n (0 to 6; n = 6 "
 "when lin[14] down to lin[9] all equal s). Then exp = 7 - n, and man is the 10-bit field lin[15 - n] down to "
 "lin[6 - n] (so man = lin[15:6] when n = 0 and man = lin[9:0] when n = 6).\n"
 f"For example (hex), lin = 4000 gives man = {ref_lin2exp(0x4000)[0]:X}, exp = {ref_lin2exp(0x4000)[1]}; lin = FF80 gives "
 f"man = {ref_lin2exp(0xFF80)[0]:X}, exp = {ref_lin2exp(0xFF80)[1]}; lin = 0005 gives man = {ref_lin2exp(5)[0]:X}, "
 f"exp = {ref_lin2exp(5)[1]}; lin = 8000 gives man = {ref_lin2exp(0x8000)[0]:X}, exp = {ref_lin2exp(0x8000)[1]}.")
D["usbh_crc16"] = (
 "This circuit performs one byte of the CRC-16 calculation used by USB data packets. " + COMB +
 "Bit 0 is the least significant bit. Start with c = crc_i XOR data_i, where data_i is placed in the low 8 bits (bits "
 "15 to 8 of c are those of crc_i). Then repeat the following step exactly 8 times: if bit 0 of c is 1, c becomes "
 "(c shifted right by one place) XOR A001 (hex); otherwise c becomes c shifted right by one place (a 0 enters at "
 "bit 15). crc_o is the final c.\n"
 f"For example (hex), crc_i = FFFF and data_i = 00 give crc_o = {ref_crc16(0xFFFF, 0)[0]:04X}; crc_i = 0000 and "
 f"data_i = 01 give {ref_crc16(0, 1)[0]:04X}; crc_i = 1234 and data_i = 56 give {ref_crc16(0x1234, 0x56)[0]:04X}.")
D["c906_booth_code33"] = (
 "This circuit is one radix-4 Booth partial-product selector for a 33-bit multiplicand A. " + COMB +
 "Bit 0 is the least significant bit; all operations are on the stated widths. The 3-bit input code selects:\n"
 " - product (33 bits): 0 when code is 000 or 111; A when code is 001 or 010; A[31:0] shifted left by one place with "
 "0 in bit 0 (that is, 2 * A modulo 2^33) when code is 011; the bitwise inverse of A[31:0], shifted left by one place "
 "with 0 in bit 0, when code is 100; and the bitwise inverse of all 33 bits of A when code is 101 or 110.\n"
 " - sn (1 bit): 1 when code is 000 or 111; the inverse of A[32] when code is 001, 010 or 011; and A[32] itself when "
 "code is 100, 101 or 110.\n"
 " - h (2 bits): 10 when code is 100; 01 when code is 101 or 110; and 00 for every other code.\n"
 "Codes are written in binary. For example, with A = 1_0000_0001 (hex) and code = 100, product = "
 f"{ref_booth(0x100000001, 4)[1]:09X} (hex), sn = {ref_booth(0x100000001, 4)[2]} and h = 10.")
D["c906_plic_arb4"] = (
 "This circuit picks the highest-priority request among four interrupt requesters. " + COMB +
 "Requester k (k = 0 to 3) has a 7-bit id id_k = int_in_id[7k+6 : 7k], a 6-bit unsigned priority p_k = "
 "int_in_prio[6k+5 : 6k] and a request bit r_k = int_in_req[k]. The choice is made in two rounds.\n"
 " - Round 1, pair A (requesters 0 and 1): requester 0 wins if r_0 = 1 and either r_1 = 0 or p_0 >= p_1; otherwise "
 "requester 1 wins (this includes the case where neither requests). Pair A is active if r_0 or r_1 is 1. Pair B "
 "(requesters 2 and 3) is decided the same way: requester 2 wins if r_2 = 1 and either r_3 = 0 or p_2 >= p_3; otherwise "
 "requester 3 wins; pair B is active if r_2 or r_3 is 1.\n"
 " - Round 2: the winner of pair A is chosen if pair A is active and either pair B is not active or (priority of pair "
 "A's winner) >= (priority of pair B's winner); otherwise the winner of pair B is chosen.\n"
 "int_out_id and int_out_prio are the id and priority of the chosen requester, even when nobody requests (then the "
 "chosen requester is 3). int_out_req is 1 when at least one r_k is 1, and 0 otherwise. Ties always go to the "
 "lower-numbered side.")
D["serv_rf_if"] = (
 "This circuit routes register-file read and write ports for a bit-serial RISC-V core with four extra machine registers. "
 + COMB + "Multi-bit values are unsigned with bit 0 least significant; values written as 6-digit patterns are binary.\n"
 " - Write data: rd = (i_rd_alu_en AND i_alu_rd) OR (i_rd_csr_en AND i_csr_rd) OR (i_rd_mem_en AND i_mem_rd) OR "
 "i_ctrl_rd. mtval = i_bad_pc when i_mtval_pc is 1, and i_bufreg_q otherwise. When i_trap is 1: o_wdata0 = mtval and "
 "o_wdata1 = i_mepc. When i_trap is 0: o_wdata0 = rd and o_wdata1 = i_csr.\n"
 " - Write addresses: when i_trap is 1, o_wreg0 = 100011 and o_wreg1 = 100010. When i_trap is 0, o_wreg0 is i_rd_waddr "
 "with a 0 added on top (bit 5 = 0), and o_wreg1 = 1000 followed by i_csr_addr (bits 5 to 2 are 1000, bits 1 to 0 are "
 "i_csr_addr).\n"
 " - Write enables: o_wen0 = i_cnt_en AND (i_trap OR (i_rd_wen AND i_rd_waddr is not zero)). o_wen1 = i_cnt_en AND "
 "(i_trap OR i_csr_en).\n"
 " - Read addresses: o_rreg0 is i_rs1_raddr with bit 5 = 0. Let q = 1 when i_trap, i_mret and i_csr_en are all 0, and "
 "q = 0 otherwise. o_rreg1 bit 5 = NOT q; o_rreg1 bits 4 to 2 = i_rs2_raddr[4:2] when q = 1 and 000 when q = 0; "
 "o_rreg1 bit 1 = i_mret OR (i_csr_en AND i_csr_addr[1]) OR (q AND i_rs2_raddr[1]); o_rreg1 bit 0 = i_trap OR "
 "(i_csr_en AND i_csr_addr[0]) OR (q AND i_rs2_raddr[0]).\n"
 " - Read data: o_rs1 = i_rdata0; o_rs2 = i_rdata1; o_csr_pc = i_rdata1; o_csr = i_rdata1 AND i_csr_en.")

# ============================================================== description-only models
def dm_pg_dt(block, fnum, detune):
    f = [(fnum >> i) & 1 for i in range(11)]
    k = (1 if (f[9] or f[8] or f[7]) else 0) if f[10] else (1 if (f[9] and f[8] and f[7]) else 0)
    kc = block * 4 + f[10] * 2 + k
    d = detune % 4
    kf = (kc + [0, -4, 4, 8][d]) % 64
    p = [16, 17, 19, 20, 22, 24, 26, 29][kf % 8]
    g = kf // 8
    u = [p // 16, p // 8, p // 4, p // 2, p, 2 * p, 0, 0][g]
    m = min(u, [0, 8, 16, 22][d])
    return (kc, m if detune < 4 else (64 - m) % 64)
def dm_eg_final(lfo, amsen, ams, tl, eg, ssg):
    v = lfo % 64 if lfo < 64 else 63 - lfo % 64
    a = 0 if not amsen else [0, v // 4, v, 2 * v][ams]
    e = eg if not ssg else (512 - eg) % 1024
    s = 8 * tl + e + a
    return (s if s < 1024 else 1023,)
def dm_pg_inc(block, fnum, pm):
    pmv = pm - 512 if pm >= 256 else pm
    t = (2 * fnum + pmv) % 4096
    return ([t // 4, t // 2, t][block] if block < 3 else t * 2 ** (block - 2),)
def dm_lin2exp(lin):
    s = lin >> 15
    n = 0
    for i in range(14, 8, -1):
        if (lin >> i) & 1 != s:
            break
        n += 1
    return ((lin >> (6 - n)) % 1024, 7 - n)
def dm_crc16(crc, data):
    c = crc ^ data
    for _ in range(8):
        c = (c // 2) ^ 0xA001 if c % 2 else c // 2
    return (c,)
def dm_booth(A, code):
    lo32 = A % 2 ** 32
    inv32 = (2 ** 32 - 1) - lo32
    prod = [0, A, A, (2 * A) % 2 ** 33, (2 * inv32) % 2 ** 33, (2 ** 33 - 1) - A, (2 ** 33 - 1) - A, 0][code]
    a32 = A >> 32
    sn = 1 if code in (0, 7) else (1 - a32 if code in (1, 2, 3) else a32)
    h = 2 if code == 4 else (1 if code in (5, 6) else 0)
    return (h, prod, sn)
def dm_plic(ids, prios, req):
    idk = [(ids >> (7 * k)) % 128 for k in range(4)]
    pk = [(prios >> (6 * k)) % 64 for k in range(4)]
    rk = [(req >> k) % 2 for k in range(4)]
    a = 0 if (rk[0] == 1 and (rk[1] == 0 or pk[0] >= pk[1])) else 1
    b = 2 if (rk[2] == 1 and (rk[3] == 0 or pk[2] >= pk[3])) else 3
    act_a, act_b = rk[0] or rk[1], rk[2] or rk[3]
    w = a if (act_a and (not act_b or pk[a] >= pk[b])) else b
    return (idk[w], pk[w], 1 if any(rk) else 0)
def dm_serv(*v):
    x = dict(zip([n for n, _ in SERV_IN], v))
    rd = (x["i_rd_alu_en"] & x["i_alu_rd"]) | (x["i_rd_csr_en"] & x["i_csr_rd"]) | (x["i_rd_mem_en"] & x["i_mem_rd"]) | x["i_ctrl_rd"]
    mtval = x["i_bad_pc"] if x["i_mtval_pc"] == 1 else x["i_bufreg_q"]
    if x["i_trap"]:
        wd0, wd1, wr0, wr1 = mtval, x["i_mepc"], 0b100011, 0b100010
    else:
        wd0, wd1, wr0, wr1 = rd, x["i_csr"], x["i_rd_waddr"], 32 + x["i_csr_addr"]
    we0 = x["i_cnt_en"] & (x["i_trap"] | (x["i_rd_wen"] & (1 if x["i_rd_waddr"] else 0)))
    we1 = x["i_cnt_en"] & (x["i_trap"] | x["i_csr_en"])
    q = 1 if not (x["i_trap"] or x["i_mret"] or x["i_csr_en"]) else 0
    r2 = x["i_rs2_raddr"]; ca = x["i_csr_addr"]; ce = x["i_csr_en"]
    b1 = x["i_mret"] | (ce & (ca >> 1)) | (q & ((r2 >> 1) & 1))
    b0 = x["i_trap"] | (ce & (ca & 1)) | (q & (r2 & 1))
    rr1 = (1 - q) * 32 + ((r2 >> 2) if q else 0) * 4 + b1 * 2 + b0
    return (wr0, wr1, we0, we1, wd0, wd1, x["i_rs1_raddr"], rr1, x["i_rdata1"], x["i_rdata1"] & ce, x["i_rdata0"], x["i_rdata1"])

# ============================================================== candidates (Verilog + model)
def mod(ports, body):
    return "module TopModule(" + ", ".join(ports) + ");\n" + body + "endmodule\n"

PGDT_P = ["input [2:0] block", "input [10:0] fnum", "input [2:0] detune", "output [4:0] keycode", "output [5:0] detune_signed"]
def pgdt_v(off1="6'd60", lim3="5'd22", kbit="fnum[10] ? (fnum[9] | fnum[8] | fnum[7]) : (fnum[9] & fnum[8] & fnum[7])"):
    return mod(PGDT_P,
      f"  wire k = {kbit};\n  assign keycode = {{block, fnum[10], k}};\n"
      "  wire [1:0] d = detune[1:0];\n"
      f"  wire [5:0] kf = {{1'b0, keycode}} + (d == 2'd0 ? 6'd0 : d == 2'd1 ? {off1} : d == 2'd2 ? 6'd4 : 6'd8);\n"
      "  reg [4:0] p;\n  reg [5:0] u;\n"
      "  always @(*) begin\n    case (kf[2:0])\n      3'd0: p = 5'd16; 3'd1: p = 5'd17; 3'd2: p = 5'd19; 3'd3: p = 5'd20;\n"
      "      3'd4: p = 5'd22; 3'd5: p = 5'd24; 3'd6: p = 5'd26; default: p = 5'd29;\n    endcase\n"
      "    case (kf[5:3])\n      3'd0: u = {5'd0, p[4]}; 3'd1: u = {4'd0, p[4:3]}; 3'd2: u = {3'd0, p[4:2]};\n"
      "      3'd3: u = {2'd0, p[4:1]}; 3'd4: u = {1'b0, p}; 3'd5: u = {p, 1'b0}; default: u = 6'd0;\n    endcase\n  end\n"
      f"  wire [5:0] L = (d == 2'd0) ? 6'd0 : (d == 2'd1) ? 6'd8 : (d == 2'd2) ? 6'd16 : {{1'b0, {lim3}}};\n"
      "  wire [5:0] m = (u < L) ? u : L;\n"
      "  assign detune_signed = detune[2] ? (6'd0 - m) : m;\n")
def pgdt_m(off1=-4, lim3=22, kbit=None):
    def f(block, fnum, detune):
        f10 = bit(fnum, 10); f97 = (fnum >> 7) & 7
        k = kbit(fnum) if kbit else ((f97 != 0) if f10 else (f97 == 7))
        kc = (block << 2) | (f10 << 1) | int(k)
        d = detune & 3
        kf = (kc + [0, off1, 4, 8][d]) & 63
        p = POW2[kf & 7]
        u = [p >> 4, p >> 3, p >> 2, p >> 1, p, (p << 1) & 63, 0, 0][kf >> 3]
        m = min(u, [0, 8, 16, lim3][d])
        return (kc, m if not bit(detune, 2) else (-m) & 63)
    return f
EGF_P = ["input [6:0] lfo_mod", "input amsen", "input [1:0] ams", "input [6:0] tl", "input [9:0] eg_pure_in", "input ssg_inv",
         "output [9:0] eg_limited"]
def egf_v(sat="s[11:10] != 2'b00", inv="10'h200 - eg_pure_in", am1="{8'd0, v[5:2]}"):
    return mod(EGF_P,
      "  wire [5:0] v = lfo_mod[6] ? ~lfo_mod[5:0] : lfo_mod[5:0];\n"
      f"  wire [11:0] a = !amsen ? 12'd0 : (ams == 2'b01) ? {am1} : (ams == 2'b10) ? {{6'd0, v}} : (ams == 2'b11) ? {{5'd0, v, 1'b0}} : 12'd0;\n"
      f"  wire [9:0] e = ssg_inv ? ({inv}) : eg_pure_in;\n"
      "  wire [11:0] s = {2'b00, tl, 3'b000} + {2'b00, e} + a;\n"
      f"  assign eg_limited = ({sat}) ? 10'h3ff : s[9:0];\n")
def egf_m(sat_bit11_only=False, inv1024=False, am1_half=False):
    def f(lfo, amsen, ams, tl, eg, ssg):
        v = (~lfo & 63) if bit(lfo, 6) else lfo & 63
        a = 0 if not amsen else [0, (v >> 1) if am1_half else (v >> 2), v, v << 1][ams]
        e = (((0x400 if inv1024 else 0x200) - eg) & 0x3FF) if ssg else eg
        s = (8 * tl + e + a) & 0xFFF
        over = (s >> 11) & 1 if sat_bit11_only else (s >> 10) != 0
        return (0x3FF if over else s & 0x3FF,)
    return f
PGI_P = ["input [2:0] block", "input [10:0] fnum", "input [8:0] pm_offset", "output [16:0] phinc_pure"]
def pgi_v(ext="{{3{pm_offset[8]}}, pm_offset}", width=12, swap01=False):
    t = f"  wire [{width-1}:0] t = {{{'1' if width==12 else '2'}'b0, fnum, 1'b0}} + {ext};\n" if False else None
    pad = width - 12
    ext_w = ext if width == 12 else "{{4{pm_offset[8]}}, pm_offset}"
    body = (f"  wire [{width-1}:0] t = {{{pad + 1}'b0, fnum}} * 2 + {ext_w};\n" if pad else
            f"  wire [11:0] t = {{fnum, 1'b0}} + {ext_w};\n")
    s0, s1 = ("t >> 1", "t >> 2") if swap01 else ("t >> 2", "t >> 1")
    body += ("  reg [16:0] r;\n  always @(*) begin\n    case (block)\n"
             f"      3'd0: r = {s0};\n      3'd1: r = {s1};\n      3'd2: r = t;\n      3'd3: r = t << 1;\n"
             "      3'd4: r = t << 2;\n      3'd5: r = t << 3;\n      3'd6: r = t << 4;\n      default: r = t << 5;\n    endcase\n  end\n"
             "  assign phinc_pure = r;\n")
    return mod(PGI_P, body)
def pgi_m(zext=False, width=12, swap01=False):
    def f(block, fnum, pm):
        pmv = pm if zext else sext(pm, 9)
        t = (2 * fnum + pmv) & mask(width)
        sh = {0: -2, 1: -1}.get(block, block - 2)
        if swap01 and block in (0, 1):
            sh = -1 if block == 0 else -2
        r = (t >> -sh) if sh < 0 else (t << sh)
        return (r & 0x1FFFF,)
    return f
L2E_P = ["input [15:0] lin", "output [9:0] man", "output [2:0] exp"]
def l2e_v(signaware=True, nmax=6, off=0):
    eqs = []
    for n in range(7):
        ref = "lin[15]" if signaware else "1'b0"
        bits = " && ".join(f"(lin[{14-i}] == {ref})" for i in range(n)) or "1'b1"
        stop = f"(lin[{14-n}] != {ref})" if n < 6 else "1'b1"
        eqs.append((n, f"({bits}) && {stop}"))
    body = "  reg [9:0] m;\n  reg [2:0] e;\n  always @(*) begin\n    m = lin[9:0];\n    e = 3'd1;\n"
    first = True
    for n, cond in eqs:
        nn = min(n, nmax)
        hi, lo = 15 - nn - off, 6 - nn - off
        rng = f"lin[{hi}:{lo}]" if lo >= 0 else f"{{lin[{hi}:0], {-lo}'b0}}"
        body += f"    {'if' if first else 'else if'} ({cond}) begin m = {rng}; e = 3'd{7-nn}; end\n"
        first = False
    body += "  end\n  assign man = m;\n  assign exp = e;\n"
    return mod(L2E_P, body)
def l2e_m(signaware=True, nmax=6, off=0):
    def f(lin):
        s = (lin >> 15) if signaware else 0
        n = 0
        for i in range(14, 8, -1):
            if (lin >> i) & 1 != s:
                break
            n += 1
        n = min(n, nmax)
        sh = 6 - n - off
        man = ((lin >> sh) if sh >= 0 else (lin << -sh)) & 0x3FF
        return (man, 7 - n)
    return f
CRC_P = ["input [15:0] crc_i", "input [7:0] data_i", "output [15:0] crc_o"]
def crc_v(poly="16'hA001", steps=8, hi=False):
    s = "  wire [15:0] c0 = crc_i ^ " + ("{data_i, 8'h00}" if hi else "{8'h00, data_i}") + ";\n"
    for i in range(steps):
        s += f"  wire [15:0] c{i+1} = c{i}[0] ? ({{1'b0, c{i}[15:1]}} ^ {poly}) : {{1'b0, c{i}[15:1]}};\n"
    s += f"  assign crc_o = c{steps};\n"
    return mod(CRC_P, s)
def crc_m(poly=0xA001, steps=8, hi=False):
    def f(crc, data):
        c = crc ^ ((data << 8) if hi else data)
        for _ in range(steps):
            c = (c >> 1) ^ (poly if c & 1 else 0)
        return (c,)
    return f
BO_P = ["input [32:0] A", "input [2:0] code", "output [1:0] h", "output [32:0] product", "output sn"]
def bo_v(p3="{A[31:0], 1'b0}", sn7="1'b1", h4="2'b10"):
    return mod(BO_P,
      "  reg [32:0] p;\n  reg s;\n  reg [1:0] hh;\n  always @(*) begin\n    case (code)\n"
      "      3'b000: begin p = 33'd0; s = 1'b1; hh = 2'b00; end\n"
      "      3'b001: begin p = A; s = ~A[32]; hh = 2'b00; end\n"
      "      3'b010: begin p = A; s = ~A[32]; hh = 2'b00; end\n"
      f"      3'b011: begin p = {p3}; s = ~A[32]; hh = 2'b00; end\n"
      f"      3'b100: begin p = {{~A[31:0], 1'b0}}; s = A[32]; hh = {h4}; end\n"
      "      3'b101: begin p = ~A; s = A[32]; hh = 2'b01; end\n"
      "      3'b110: begin p = ~A; s = A[32]; hh = 2'b01; end\n"
      f"      default: begin p = 33'd0; s = {sn7}; hh = 2'b00; end\n    endcase\n  end\n"
      "  assign product = p;\n  assign sn = s;\n  assign h = hh;\n")
def bo_m(p3_plain=False, sn7=1, h4=2):
    def f(A, code):
        h, p, s = ref_booth(A, code)
        if code == 3 and p3_plain: p = A
        if code == 7: s = sn7
        if code == 4: h = h4
        return (h, p, s)
    return f
PL_P = ["input [27:0] int_in_id", "input [23:0] int_in_prio", "input [3:0] int_in_req", "output [6:0] int_out_id",
        "output [5:0] int_out_prio", "output int_out_req"]
def pl_v(cmp=">=", final_any=True, zero_when_idle=False):
    fin = "oa && (!ob || pa >= pb)" if final_any else "oa && (pa >= pb)"
    s = ("  wire [5:0] p0 = int_in_prio[5:0], p1 = int_in_prio[11:6], p2 = int_in_prio[17:12], p3 = int_in_prio[23:18];\n"
         "  wire [6:0] i0 = int_in_id[6:0], i1 = int_in_id[13:7], i2 = int_in_id[20:14], i3 = int_in_id[27:21];\n"
         "  wire [3:0] r = int_in_req;\n"
         f"  wire sa = r[0] && (!r[1] || p0 {cmp} p1);\n  wire sb = r[2] && (!r[3] || p2 {cmp} p3);\n"
         "  wire oa = r[0] | r[1];\n  wire ob = r[2] | r[3];\n"
         "  wire [5:0] pa = sa ? p0 : p1;\n  wire [6:0] ia = sa ? i0 : i1;\n"
         "  wire [5:0] pb = sb ? p2 : p3;\n  wire [6:0] ib = sb ? i2 : i3;\n"
         f"  wire sf = {fin};\n  assign int_out_req = oa | ob;\n")
    if zero_when_idle:
        s += "  assign int_out_prio = int_out_req ? (sf ? pa : pb) : 6'd0;\n  assign int_out_id = int_out_req ? (sf ? ia : ib) : 7'd0;\n"
    else:
        s += "  assign int_out_prio = sf ? pa : pb;\n  assign int_out_id = sf ? ia : ib;\n"
    return mod(PL_P, s)
def pl_m(strict=False, final_any=True, zero_when_idle=False):
    def f(ids, prios, req):
        I = [(ids >> (7 * k)) & 0x7F for k in range(4)]; P = [(prios >> (6 * k)) & 0x3F for k in range(4)]
        R = [bit(req, k) for k in range(4)]
        ge = (lambda a, b: a > b) if strict else (lambda a, b: a >= b)
        a = 0 if (R[0] and (not R[1] or ge(P[0], P[1]))) else 1
        b = 2 if (R[2] and (not R[3] or ge(P[2], P[3]))) else 3
        oa, ob = R[0] or R[1], R[2] or R[3]
        sf = (oa and (not ob or P[a] >= P[b])) if final_any else (oa and P[a] >= P[b])
        w = a if sf else b
        if zero_when_idle and not (oa or ob):
            return (0, 0, 0)
        return (I[w], P[w], int(oa or ob))
    return f
SV_P = ["input " + (f"[{w-1}:0] " if w > 1 else "") + n for n, w in SERV_IN] + \
       ["output " + (f"[{w-1}:0] " if w > 1 else "") + n for n, w in SERV_OUT]
def sv_v(waddr_check=True, swap_trap_regs=False, mret_bit=True):
    wen = "(i_rd_wen & (|i_rd_waddr))" if waddr_check else "i_rd_wen"
    r0, r1 = ("6'b100010", "6'b100011") if swap_trap_regs else ("6'b100011", "6'b100010")
    mret = "i_mret | " if mret_bit else ""
    return mod(SV_P,
      "  wire rd = (i_rd_alu_en & i_alu_rd) | (i_rd_csr_en & i_csr_rd) | (i_rd_mem_en & i_mem_rd) | i_ctrl_rd;\n"
      "  wire mtval = i_mtval_pc ? i_bad_pc : i_bufreg_q;\n"
      "  assign o_wdata0 = i_trap ? mtval : rd;\n  assign o_wdata1 = i_trap ? i_mepc : i_csr;\n"
      f"  assign o_wreg0 = i_trap ? {r0} : {{1'b0, i_rd_waddr}};\n"
      f"  assign o_wreg1 = i_trap ? {r1} : {{4'b1000, i_csr_addr}};\n"
      f"  assign o_wen0 = i_cnt_en & (i_trap | {wen});\n  assign o_wen1 = i_cnt_en & (i_trap | i_csr_en);\n"
      "  assign o_rreg0 = {1'b0, i_rs1_raddr};\n  wire q = ~(i_trap | i_mret | i_csr_en);\n"
      "  assign o_rreg1[5] = ~q;\n  assign o_rreg1[4:2] = q ? i_rs2_raddr[4:2] : 3'b000;\n"
      f"  assign o_rreg1[1] = {mret}(i_csr_en & i_csr_addr[1]) | (q & i_rs2_raddr[1]);\n"
      "  assign o_rreg1[0] = i_trap | (i_csr_en & i_csr_addr[0]) | (q & i_rs2_raddr[0]);\n"
      "  assign o_rs1 = i_rdata0;\n  assign o_rs2 = i_rdata1;\n  assign o_csr_pc = i_rdata1;\n  assign o_csr = i_rdata1 & i_csr_en;\n")
def sv_m(waddr_check=True, swap_trap_regs=False, mret_bit=True):
    def f(*v):
        o = list(ref_serv(*v))
        x = dict(zip([n for n, _ in SERV_IN], v))
        if not waddr_check:
            o[2] = x["i_cnt_en"] & (x["i_trap"] | x["i_rd_wen"])
        if swap_trap_regs and x["i_trap"]:
            o[0], o[1] = 0b100010, 0b100011
        if not mret_bit:
            q = 1 - (x["i_trap"] | x["i_mret"] | x["i_csr_en"])
            b1 = (x["i_csr_en"] & (x["i_csr_addr"] >> 1)) | (q & ((x["i_rs2_raddr"] >> 1) & 1))
            o[7] = (o[7] & ~2) | (b1 << 1)
        return tuple(o)
    return f

CAND = {
 "jt12_pg_detune": [
  ("P1", "correct", "semantic_rewrite", "the steps written with wires and two case statements", pgdt_v(), pgdt_m()),
  ("W1", "wrong", "offset_sign", "detune[1:0] = 01 adds +4 instead of -4", pgdt_v(off1="6'd4"), pgdt_m(off1=4)),
  ("W2", "wrong", "limit_value", "the limit for d = 3 is 24 instead of 22", pgdt_v(lim3="5'd24"), pgdt_m(lim3=24)),
  ("W3", "wrong", "keycode_rule", "k uses 'any of fnum[9:7]' for both values of fnum[10]",
   pgdt_v(kbit="fnum[9] | fnum[8] | fnum[7]"), pgdt_m(kbit=lambda fn: ((fn >> 7) & 7) != 0)),
 ],
 "jt12_eg_final": [
  ("P1", "correct", "semantic_rewrite", "one 12-bit sum and a saturation test", egf_v(), egf_m()),
  ("W1", "wrong", "saturation_threshold", "saturates only when bit 11 of the sum is set", egf_v(sat="s[11]"), egf_m(sat_bit11_only=True)),
  ("W2", "wrong", "inversion_constant", "ssg_inv uses 1024 - eg_pure_in", egf_v(inv="10'd0 - eg_pure_in"), egf_m(inv1024=True)),
  ("W3", "wrong", "modulation_scale", "ams = 01 gives v / 2", egf_v(am1="{7'd0, v[5:1]}"), egf_m(am1_half=True)),
 ],
 "jt12_pg_inc": [
  ("P1", "correct", "semantic_rewrite", "a 12-bit sum and a case on block", pgi_v(), pgi_m()),
  ("W1", "wrong", "zero_extension", "pm_offset zero-extended instead of sign-extended", pgi_v(ext="{3'b000, pm_offset}"), pgi_m(zext=True)),
  ("W2", "wrong", "shift_swap", "block 0 and block 1 shifts swapped", pgi_v(swap01=True), pgi_m(swap01=True)),
  ("W3", "wrong", "no_wrap", "t kept to 13 bits, so the sum does not wrap at 4096", pgi_v(width=13), pgi_m(width=13)),
 ],
 "jt51_lin2exp": [
  ("P1", "correct", "semantic_rewrite", "an if/else chain over the run length", l2e_v(), l2e_m()),
  ("W1", "wrong", "run_capped", "the run length is capped at 5 (exp never below 2)", l2e_v(nmax=5), l2e_m(nmax=5)),
  ("W2", "wrong", "sign_unaware", "counts leading zeros even for negative samples", l2e_v(signaware=False), l2e_m(signaware=False)),
  ("W3", "wrong", "field_off_by_one", "the mantissa field taken one place lower", l2e_v(off=1), l2e_m(off=1)),
 ],
 "usbh_crc16": [
  ("P1", "correct", "semantic_rewrite", "the eight steps unrolled", crc_v(), crc_m()),
  ("W1", "wrong", "wrong_constant", "XOR with 8005 instead of A001", crc_v(poly="16'h8005"), crc_m(poly=0x8005)),
  ("W2", "wrong", "seven_steps", "only seven steps", crc_v(steps=7), crc_m(steps=7)),
  ("W3", "wrong", "data_in_high_byte", "data_i XORed into bits 15 to 8", crc_v(hi=True), crc_m(hi=True)),
 ],
 "c906_booth_code33": [
  ("P1", "correct", "semantic_rewrite", "one case statement for all three outputs", bo_v(), bo_m()),
  ("W1", "wrong", "missing_double", "code 011 gives A instead of 2 * A", bo_v(p3="A"), bo_m(p3_plain=True)),
  ("W2", "wrong", "sign_bit_code7", "sn is 0 for code 111", bo_v(sn7="1'b0"), bo_m(sn7=0)),
  ("W3", "wrong", "h_code4", "h is 01 for code 100", bo_v(h4="2'b01"), bo_m(h4=1)),
 ],
 "c906_plic_arb4": [
  ("P1", "correct", "semantic_rewrite", "two rounds written with wires", pl_v(), pl_m()),
  ("W1", "wrong", "tie_rule", "first-round ties go to the higher-numbered requester", pl_v(cmp=">"), pl_m(strict=True)),
  ("W2", "wrong", "final_ignores_activity", "round 2 compares priorities without checking pair B is active", pl_v(final_any=False), pl_m(final_any=False)),
  ("W3", "wrong", "idle_zero", "id and priority forced to 0 when nobody requests", pl_v(zero_when_idle=True), pl_m(zero_when_idle=True)),
 ],
 "serv_rf_if": [
  ("P1", "correct", "semantic_rewrite", "each output written out", sv_v(), sv_m()),
  ("W1", "wrong", "x0_write_allowed", "o_wen0 ignores whether i_rd_waddr is zero", sv_v(waddr_check=False), sv_m(waddr_check=False)),
  ("W2", "wrong", "trap_registers_swapped", "on a trap o_wreg0 and o_wreg1 swapped", sv_v(swap_trap_regs=True), sv_m(swap_trap_regs=True)),
  ("W3", "wrong", "mret_address", "o_rreg1 bit 1 leaves out i_mret", sv_v(mret_bit=False), sv_m(mret_bit=False)),
 ],
}

IFACE = {
 "jt12_pg_detune": [("block", "input", 3), ("fnum", "input", 11), ("detune", "input", 3), ("keycode", "output", 5), ("detune_signed", "output", 6)],
 "jt12_eg_final": [("lfo_mod", "input", 7), ("amsen", "input", 1), ("ams", "input", 2), ("tl", "input", 7), ("eg_pure_in", "input", 10),
                   ("ssg_inv", "input", 1), ("eg_limited", "output", 10)],
 "jt12_pg_inc": [("block", "input", 3), ("fnum", "input", 11), ("pm_offset", "input", 9), ("phinc_pure", "output", 17)],
 "jt51_lin2exp": [("lin", "input", 16), ("man", "output", 10), ("exp", "output", 3)],
 "usbh_crc16": [("crc_i", "input", 16), ("data_i", "input", 8), ("crc_o", "output", 16)],
 "c906_booth_code33": [("A", "input", 33), ("code", "input", 3), ("h", "output", 2), ("product", "output", 33), ("sn", "output", 1)],
 "c906_plic_arb4": [("int_in_id", "input", 28), ("int_in_prio", "input", 24), ("int_in_req", "input", 4), ("int_out_id", "output", 7),
                    ("int_out_prio", "output", 6), ("int_out_req", "output", 1)],
 "serv_rf_if": [(n, "input", w) for n, w in SERV_IN] + [(n, "output", w) for n, w in SERV_OUT],
}
REF = {"jt12_pg_detune": ref_pg_dt, "jt12_eg_final": ref_eg_final, "jt12_pg_inc": ref_pg_inc, "jt51_lin2exp": ref_lin2exp,
       "usbh_crc16": ref_crc16, "c906_booth_code33": ref_booth, "c906_plic_arb4": ref_plic, "serv_rf_if": ref_serv}
DES = {"jt12_pg_detune": dm_pg_dt, "jt12_eg_final": dm_eg_final, "jt12_pg_inc": dm_pg_inc, "jt51_lin2exp": dm_lin2exp,
       "usbh_crc16": dm_crc16, "c906_booth_code33": dm_booth, "c906_plic_arb4": dm_plic, "serv_rf_if": dm_serv}
SCOPE = {
 "jt12_pg_detune": ["keycode bit 0: both values of fnum[10] stated", "offset a for all four d", "all 8 table entries",
                    "u for every g (0-7) incl. 'rounded down'", "limit for all four d; magnitude = min", "sign rule for both detune[2] values"],
 "jt12_eg_final": ["v for both lfo_mod[6] values", "a: amsen = 0 and all four ams codes", "e for both ssg_inv values, modulo stated",
                   "exact sum stated (no bits dropped)", "saturation: both sides of 1024"],
 "jt12_pg_inc": ["pm_offset signedness stated", "modulo 4096 wrap stated", "phinc for every block 0-7"],
 "jt51_lin2exp": ["run counted from lin[14] towards lin[9], stop rule and n = 6 case", "exp and man as functions of n",
                  "negative and positive samples both covered by 'equal to s'"],
 "usbh_crc16": ["initial XOR with data in the low byte", "8 steps, both branches of the step", "0 shifted in at bit 15"],
 "c906_booth_code33": ["product for all 8 codes", "sn for all 8 codes", "h for all 8 codes (explicit otherwise)"],
 "c906_plic_arb4": ["field positions for k = 0..3", "round-1 rule incl. neither requesting", "round-2 rule incl. B inactive",
                    "outputs when nobody requests", "tie direction"],
 "serv_rf_if": ["wdata for both i_trap values", "wreg for both i_trap values", "wen conditions incl. waddr zero",
                "q defined; every rreg1 bit given", "every read-data output given"],
}
SRC = {  # (repo dir, commit, path, top, project, url, licence, evidence, relationship)
 "jt12_pg_detune": ("jotego_jt12", "efa4068a12c9771643fb98bcaaea58c860f5b000", "hdl/jt12_pg_dt.v", "jt12_pg_dt", "jt12",
                    "https://github.com/jotego/jt12", "GPL-3.0-or-later", "LICENSE + per-file GPL header", "author group jotego (jt12, jt51)"),
 "jt12_eg_final": ("jotego_jt12", "efa4068a12c9771643fb98bcaaea58c860f5b000", "hdl/jt12_eg_final.v", "jt12_eg_final", "jt12",
                   "https://github.com/jotego/jt12", "GPL-3.0-or-later", "LICENSE + per-file GPL header", "author group jotego (jt12, jt51)"),
 "jt12_pg_inc": ("jotego_jt12", "efa4068a12c9771643fb98bcaaea58c860f5b000", "hdl/jt12_pg_inc.v", "jt12_pg_inc", "jt12",
                 "https://github.com/jotego/jt12", "GPL-3.0-or-later", "LICENSE + per-file GPL header", "author group jotego (jt12, jt51)"),
 "jt51_lin2exp": ("jotego_jt51", "2ca6601e6e69e1a3a529920506ee0657ccd30513", "hdl/jt51_lin2exp.v", "jt51_lin2exp", "jt51",
                  "https://github.com/jotego/jt51", "GPL-3.0-or-later", "LICENSE + per-file GPL header", "author group jotego (jt12, jt51)"),
 "usbh_crc16": ("ultraembedded_core_usb_host", "81eb9f131dbb434a9047ae074fea5c31ef46ce5d", "src_v/usbh_crc16.v", "usbh_crc16",
                "core_usb_host", "https://github.com/ultraembedded/core_usb_host", "GPL-2.0-or-later",
                "per-file GPL-2.0-or-later header; repository LICENSE is GPL-3.0", "author group ultraembedded (riscv, biriscv screened earlier)"),
 "c906_booth_code33": ("T-head-Semi_openc906", "b0c06eb1f8b3bae663bd8b87eac89ff48e68a57f",
                       "C906_RTL_FACTORY/gen_rtl/iu/rtl/booth_code_33_bit.v", "booth_code_33_bit", "openc906",
                       "https://github.com/T-head-Semi/openc906", "Apache-2.0", "LICENSE + per-file Apache header", "none"),
 "c906_plic_arb4": ("T-head-Semi_openc906", "b0c06eb1f8b3bae663bd8b87eac89ff48e68a57f",
                    "C906_RTL_FACTORY/gen_rtl/plic/rtl/plic_granu2_arb.v", "plic_granu2_arb", "openc906",
                    "https://github.com/T-head-Semi/openc906", "Apache-2.0", "LICENSE + per-file Apache header", "none"),
 "serv_rf_if": ("olofk_serv", "f200eb2ed7b69ac1c6b8eddd47654522aeee5ce8", "rtl/serv_rf_if.v", "serv_rf_if", "serv",
                "https://github.com/olofk/serv", "ISC", "LICENSE + per-file SPDX ISC", "none"),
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
    rng = random.Random(20261023)
    for _ in range(100000):
        yield [rng.getrandbits(w) for w in ws]
    if tid == "c906_booth_code33":
        for A in (0, 1, mask(33), 1 << 32, mask(32), 0x155555555, 0xAAAAAAAA):
            for c in range(8):
                yield [A, c]
    if tid == "c906_plic_arb4":                 # many ties and every request pattern
        for _ in range(3000):
            p = rng.getrandbits(3)
            prios = sum(((p + rng.getrandbits(1)) & 63) << (6 * k) for k in range(4))
            for req in range(16):
                yield [rng.getrandbits(28), prios, req]
    if tid == "serv_rf_if":
        for _ in range(2000):
            v = [rng.getrandbits(w) for _, w in SERV_IN]
            v[13] = 0                           # i_rd_waddr = 0
            yield v

def check():
    rep = {}
    for tid in IFACE:
        uni = list(universe(tid))
        dis = sum(1 for v in uni if tuple(REF[tid](*v)) != tuple(DES[tid](*v)))
        cands = {}
        for cid, exp, kind, desc, code, model in CAND[tid]:
            n = sum(1 for v in uni if tuple(model(*v)) != tuple(REF[tid](*v)))
            cands[cid] = (exp, n)
            assert (n == 0) == (exp == "correct"), (tid, cid, n)
        rep[tid] = {"universe": len(uni), "description_vs_reference": dis, "candidates": cands}
        assert dis == 0, (tid, dis)
    return rep

if __name__ == "__main__":
    print(json.dumps(check(), indent=1))
