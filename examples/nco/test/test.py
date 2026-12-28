# SPDX-FileCopyrightText: 2026 Adam Engelbrecht
# SPDX-License-Identifier: Apache-2.0

"""cocotb 2.x tests: NCO period and numpy.fft-style spectrum, plus PWM duty.

Waits use ClockCycles, not Timer, so the same tests can run on a Tiny Tapeout demo board.
The toolchain image has no numpy, so the spectral check uses a radix-2 FFT with the same
bins as numpy.fft.fft.
"""

import cmath
import itertools

import cocotb
from cocotb.clock import Clock
from cocotb.triggers import ClockCycles, FallingEdge, ReadOnly, RisingEdge

CLOCK_HZ = 10_000_000
PHASE_W = 12
PHASE_MASK = (1 << PHASE_W) - 1
# round(127 * sin(pi/2 * i / 16)) — keep in lockstep with src/nco.v.
MAG = (0, 12, 25, 37, 49, 60, 71, 81, 90, 98, 106, 112, 117, 122, 125, 126)
MID = 128
FFT_N = 256
FCW_SLOW = 64
FCW_FAST = 128
PWM_DUTIES = (0, 1, 64, 128, 255)


def _period_ns(clock_hz: int) -> int:
    return 1_000_000_000 // clock_hz


def sine_from_phase(phase: int) -> int:
    """Unsigned 8-bit quarter-wave sine, midscale 128. Same mapping as src/nco.v."""
    quad = (phase >> 10) & 3
    idx = (phase >> 6) & 15
    if quad in (1, 3):
        idx = 15 - idx
    mag = MAG[idx]
    if quad >= 2:
        return MID - mag
    return MID + mag


def nco_samples(fcw: int, count: int, *, phase: int) -> list[int]:
    out: list[int] = []
    for _ in range(count):
        out.append(sine_from_phase(phase))
        phase = (phase + fcw) & PHASE_MASK
    return out


def fft(samples: list[int]) -> list[complex]:
    """Radix-2 DFT, same bins as numpy.fft.fft. Length must be a power of two."""
    n = len(samples)
    if n == 1:
        return [complex(samples[0])]
    if n < 1 or n & (n - 1):
        raise ValueError("fft length must be a power of two")
    even = fft(samples[0::2])
    odd = fft(samples[1::2])
    out = [0j] * n
    for k in range(n // 2):
        twiddle = cmath.exp(-2j * cmath.pi * k / n) * odd[k]
        out[k] = even[k] + twiddle
        out[k + n // 2] = even[k] - twiddle
    return out


def peak_bin(mags: list[float]) -> int:
    """Bin of the largest non-DC bin in the real-signal half-spectrum (1 .. n/2-1)."""
    half = len(mags) // 2
    window = mags[1:half]
    return 1 + max(range(len(window)), key=lambda i: window[i])


def expected_period(fcw: int) -> int:
    return (1 << PHASE_W) // fcw


def expected_fft_bin(fcw: int, n: int = FFT_N) -> int:
    return n * fcw // (1 << PHASE_W)


def rising_mid_gaps(samples: list[int]) -> list[int]:
    crosses = [i for i in range(1, len(samples)) if samples[i - 1] < MID <= samples[i]]
    return [b - a for a, b in itertools.pairwise(crosses)]


async def reset_with(dut, *, fcw: int, duty: int) -> None:
    """Hold reset with FCW and duty driven, then release on a falling edge.

    Always waits for a falling edge first so this is safe after a ReadOnly sample
    (cocotb refuses to drive during ReadOnly).
    """
    await FallingEdge(dut.clk)
    dut.ui_in.value = duty
    dut.uio_in.value = fcw
    dut.rst_n.value = 0
    await ClockCycles(dut.clk, 5)
    await FallingEdge(dut.clk)
    dut.rst_n.value = 1
    await FallingEdge(dut.clk)


async def start(dut, *, fcw: int, duty: int) -> None:
    """Start a 10 MHz clock, hold reset, then release it with FCW and duty already driven."""
    cocotb.start_soon(Clock(dut.clk, _period_ns(CLOCK_HZ), unit="ns").start())
    dut.ena.value = 1
    await reset_with(dut, fcw=fcw, duty=duty)


async def sample_uo(dut) -> int:
    await RisingEdge(dut.clk)
    await ReadOnly()
    return int(dut.uo_out.value)


async def sample_pwm(dut) -> int:
    await RisingEdge(dut.clk)
    await ReadOnly()
    oe = int(dut.uio_oe.value)
    assert (oe & 1) == 1, "PWM should be driven on uio[0]"
    return int(dut.uio_out.value) & 1


def first_captured_phase(fcw: int) -> int:
    """Phase whose *registered* sine is sampled first after start() in RTL sim.

    start() releases reset on a falling edge and waits one more falling edge, so one
    increment has already happened: phase is FCW and sine_q is still sine(0). sample_uo
    then waits for the next rising edge, which registers sine(FCW). Gate-level netlists
    can add a cycle, so matching_phase also tries every other phase.
    """
    return fcw & PHASE_MASK


def matching_phase(samples: list[int], fcw: int) -> int:
    """Return the LUT phase that reproduces `samples`, or raise."""
    n = len(samples)
    preferred = first_captured_phase(fcw)
    if nco_samples(fcw, n, phase=preferred) == samples:
        return preferred
    head = samples[:16]
    for phase in range(1 << PHASE_W):
        if nco_samples(fcw, min(16, n), phase=phase) != head:
            continue
        if nco_samples(fcw, n, phase=phase) == samples:
            return phase
    preview = ", ".join(str(x) for x in samples[:8])
    raise AssertionError(
        f"FCW {fcw}: captured sine [{preview}, ...] does not match the Python LUT at any phase"
    )


async def capture_sine(dut, count: int) -> list[int]:
    return [await sample_uo(dut) for _ in range(count)]


def check_period_and_spectrum(samples: list[int], fcw: int) -> None:
    phase = matching_phase(samples, fcw)
    expected = nco_samples(fcw, len(samples), phase=phase)

    period = expected_period(fcw)
    gaps = rising_mid_gaps(samples)
    assert gaps, f"FCW {fcw}: no rising mid-scale crossings"
    assert all(g == period for g in gaps), f"FCW {fcw}: periods {gaps}, expected {period}"

    # numpy.fft.fft bins: N samples of a tone with `period` clocks hold N/period cycles.
    dut_mags = [abs(bin_) for bin_ in fft(samples)]
    ref_mags = [abs(bin_) for bin_ in fft(expected)]
    assert len(dut_mags) == FFT_N
    for i, (got, want) in enumerate(zip(dut_mags, ref_mags, strict=True)):
        assert abs(got - want) < 1e-9, f"FCW {fcw}: spectrum bin {i} {got} != {want}"
    bin_ = expected_fft_bin(fcw)
    assert peak_bin(dut_mags) == bin_, f"FCW {fcw}: peak bin {peak_bin(dut_mags)}, expected {bin_}"
    # Spectral purity vs the LUT reference: SFDR (fundamental over the next-highest spur).
    fund = dut_mags[bin_]
    spur = max(dut_mags[i] for i in range(1, FFT_N // 2) if i != bin_)
    ref_fund = ref_mags[bin_]
    ref_spur = max(ref_mags[i] for i in range(1, FFT_N // 2) if i != bin_)
    assert fund > spur, f"FCW {fcw}: fundamental {fund} is not above spur {spur}"
    assert abs(fund / spur - ref_fund / ref_spur) < 1e-9


@cocotb.test()
async def test_frequency_word_slow_period_and_spectrum(dut):
    """Covers: R1, R2"""
    # Sanity: the Python reference itself peaks in the numpy.fft bin the FCW predicts.
    ref = nco_samples(FCW_SLOW, FFT_N, phase=0)
    assert peak_bin([abs(bin_) for bin_ in fft(ref)]) == expected_fft_bin(FCW_SLOW)

    await start(dut, fcw=FCW_SLOW, duty=0)
    await ClockCycles(dut.clk, 8)
    check_period_and_spectrum(await capture_sine(dut, FFT_N), FCW_SLOW)


@cocotb.test()
async def test_frequency_word_fast_period_and_spectrum(dut):
    """Covers: R1, R2"""
    assert expected_period(FCW_FAST) * 2 == expected_period(FCW_SLOW)
    await start(dut, fcw=FCW_FAST, duty=0)
    await ClockCycles(dut.clk, 8)
    check_period_and_spectrum(await capture_sine(dut, FFT_N), FCW_FAST)


@cocotb.test()
async def test_pwm_duty_cycle(dut):
    """Covers: R3"""
    await start(dut, fcw=0, duty=PWM_DUTIES[0])
    for i, duty in enumerate(PWM_DUTIES):
        if i:
            await reset_with(dut, fcw=0, duty=duty)
        highs = 0
        for _ in range(256):
            highs += await sample_pwm(dut)
        assert highs == duty, f"PWM duty {duty}: high for {highs} of 256 clocks"
