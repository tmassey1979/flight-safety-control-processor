namespace Fscp.ChipEmulator;

/// <summary>Inputs presented to the chip for one clock cycle (sampled at the rising edge).</summary>
public struct ChipInputs
{
    public bool ArstN;
    // AXI4-Lite (bready/rready are inputs too; the emulator does not assume them)
    public bool AwValid, WValid, BReady, ArValid, RReady;
    public byte AwAddr, ArAddr;
    public uint WData;
    public byte WStrb;
    // PL sensor-ingress stream
    public bool SmpValid;
    public SensorSample Smp;
}

/// <summary>Metadata of one sensor sample, as carried by fscp_pkg::sample_t.</summary>
public readonly record struct SensorSample(
    byte SourceId, uint Sequence, ulong TimestampNs, byte PayloadVersion,
    bool DigestPresent, bool IntegrityOk);

/// <summary>
/// Cycle-accurate emulator of <c>hw/rtl/fscp_core.sv</c> (NUM_SRC=4, FIFO_DEPTH, REC_DEPTH,
/// NS_PER_CYCLE configurable). Every register, encoding and cycle of latency follows the RTL,
/// and <c>hw/run_sims.sh</c> checks that by running identical random traces on both.
///
/// Non-actuating: like the RTL it has no physical outputs; the output boundary only records
/// governor decisions. This is an engineering emulator, not flight software.
/// </summary>
public sealed class FscpChip
{
    public const uint ChipId = 0x4653_4350; // "FSCP"
    public int NumSources { get; }
    public int FifoDepth { get; }
    public int RecordDepth { get; }
    public ulong NsPerCycle { get; }
    public ulong Cycle { get; private set; }

    // ---------------------------------------------------------------- state
    private int _syncQ;                       // 3-stage reset synchronizer
    private bool RstN => (_syncQ & 0b100) != 0;

    private ulong _now;
    // AXI
    private bool _bValid, _rValid; private byte _bResp, _rResp; private uint _rData;
    // config / staging
    private uint _smpSeq, _smpMeta, _intent;
    private ulong _smpTs;
    private uint _cfgMaxStateAge, _cfgMaxDecAge, _cfgMaxSkew, _cfgHbMin, _cfgHbMax, _cfgDeadline = 4;
    private bool _cfgHoldDrain;
    private readonly uint[] _cfgSrcAge;
    private uint _nowHiLatch;
    // ingress
    private readonly BoundedFifo<SensorSample>[] _q;
    private uint _unknownPushes, _injectCollisions;
    private int _rrPtr;
    // validator
    private bool _vStatusValid; private SampleStatus _vStatus = SampleStatus.UnknownSource; private byte _vStatusSource;
    private readonly bool[] _hasSample, _gapPending;
    private readonly uint[] _latestSeq, _missingCount;
    private readonly ulong[] _latestTs;
    private uint _samplesRejected; private SampleStatus _lastSampleStatus = SampleStatus.UnknownSource;
    // snapshot
    private bool _snapValid, _skewPresent, _snapTaken;
    private ulong _snapCreatedAt, _skewNs;
    private FabricValidity _fabricValidity = FabricValidity.Invalid, _ingressValidity = FabricValidity.Invalid;
    private readonly SourceValidity[] _srcValidity;
    private readonly ObsReason[] _srcReason;
    private readonly ulong[] _srcAge;
    private readonly uint[] _srcSeq;
    private uint _snapshotSeq;
    // supervisor
    private uint _hbCnt, _jobCnt, _deadlineMisses, _worstJob;
    private bool _hbSeen, _jobOpen, _supHealthy, _deadlineMet = true;
    private byte _faultFlags;
    // governor
    private bool _decValid; private ushort _decReqId; private uint _decStateSeq;
    private DecisionKind _decKind = DecisionKind.Reject; private byte _decReason = ReasonCodes.SupervisorUnhealthy;
    private ulong _decAt;
    // boundary
    private readonly BoundedFifo<DecisionRecord> _records;
    private bool _mbResultValid; private BoundaryStatus _mbResult = BoundaryStatus.NotPermitted, _lastMbResult = BoundaryStatus.NotPermitted;
    private uint _mbRecorded, _mbRejected;

    private const byte GovernorTag = 0xA;

    public FscpChip(int numSources = 4, int fifoDepth = 8, int recordDepth = 16, ulong nsPerCycle = 10)
    {
        if (numSources is < 1 or > 8) throw new ArgumentOutOfRangeException(nameof(numSources));
        NumSources = numSources; FifoDepth = fifoDepth; RecordDepth = recordDepth; NsPerCycle = nsPerCycle;
        _cfgSrcAge = new uint[numSources];
        _q = Enumerable.Range(0, numSources).Select(_ => new BoundedFifo<SensorSample>(fifoDepth)).ToArray();
        _hasSample = new bool[numSources]; _gapPending = new bool[numSources];
        _latestSeq = new uint[numSources]; _missingCount = new uint[numSources]; _latestTs = new ulong[numSources];
        _srcValidity = Enumerable.Repeat(SourceValidity.Missing, numSources).ToArray();
        _srcReason = new ObsReason[numSources]; _srcAge = new ulong[numSources]; _srcSeq = new uint[numSources];
        _records = new BoundedFifo<DecisionRecord>(recordDepth);
        ApplyReset();
    }

    // ---------------------------------------------------------------- outputs (current register values)
    public bool AwReady(in ChipInputs i) => i.AwValid && i.WValid && !_bValid;
    public bool ArReady(in ChipInputs i) => i.ArValid && !_rValid;
    public bool BValid => _bValid;
    public byte BResp => _bResp;
    public bool RValid => _rValid;
    public uint RData => _rData;
    public byte RResp => _rResp;

    /// <summary>Hold the asynchronous reset input low (as pl_resetn0 low).</summary>
    public void AssertReset() { _syncQ = 0; ApplyReset(); }

    /// <summary>Advance one rising clock edge with the given inputs.</summary>
    public void Clock(in ChipInputs i)
    {
        Cycle++;
        if (!i.ArstN) { AssertReset(); return; }
        bool rstN = RstN;
        _syncQ = ((_syncQ << 1) | 1) & 0b111;
        if (!rstN) { ApplyReset(); return; }

        // ------------------------------------------------ combinational (pre-edge values)
        bool wrHs = i.AwValid && i.WValid && !_bValid;
        bool regWr = wrHs && i.WStrb == 0xF;
        bool rdHs = i.ArValid && !_rValid;
        uint regRData = ReadRegister(i.ArAddr);

        bool ctrlWr = regWr && i.AwAddr == 0x04;
        bool pushSample = ctrlWr && (i.WData & 0x01) != 0;
        bool snapCmd = ctrlWr && (i.WData & 0x02) != 0;
        bool submit = ctrlWr && (i.WData & 0x04) != 0;
        bool hbKick = ctrlWr && (i.WData & 0x08) != 0;
        bool recPop = ctrlWr && (i.WData & 0x10) != 0;

        var staged = new SensorSample((byte)(_smpMeta & 0xF), _smpSeq, _smpTs, (byte)((_smpMeta >> 8) & 0xFF),
            (_smpMeta & (1u << 16)) != 0, (_smpMeta & (1u << 17)) != 0);
        bool inPush = i.SmpValid || pushSample;
        var inSample = i.SmpValid ? i.Smp : staged;
        bool collision = i.SmpValid && pushSample;
        bool pushKnown = inSample.SourceId < NumSources;

        // drain pick (round robin)
        int pick = _rrPtr; bool pickValid = false;
        for (int k = 0; k < NumSources && !_cfgHoldDrain; k++)
        {
            int idx = (_rrPtr + k) % NumSources;
            if (!_q[idx].Empty) { pick = idx; pickValid = true; break; }
        }
        var vIn = pickValid ? _q[pick].Head : default;

        // validator verdict
        var verdict = Validate(vIn, out int vIdx, out uint gap);

        // snapshot (computed from current validator / queue state)
        // (only evaluated when it will be registered, to keep the emulator fast)
        var snap = snapCmd ? ComputeSnapshot() : default;
        var latestSeqPre = snapCmd ? (uint[])_latestSeq.Clone() : null;
        uint snapshotSeqPre = _snapshotSeq;

        // governor state input
        var stateValidity = !_snapTaken ? DataValidity.Missing : _ingressValidity switch
        {
            FabricValidity.Valid => DataValidity.Valid,
            FabricValidity.Degraded => DataValidity.Degraded,
            _ => DataValidity.Invalid,
        };
        var (decKind, decReason) = Governor.Evaluate(
            _supHealthy, _deadlineMet, stateValidity, _now, _snapCreatedAt, _cfgMaxStateAge,
            (byte)((_intent >> 16) & 0xFF), (_intent & (1u << 24)) != 0, (_intent & (1u << 25)) != 0);

        // boundary verdict on the current governor decision register
        BoundaryStatus mbVerdict =
            _decReason == 0 ? BoundaryStatus.Malformed
            : _decAt > _now || _now - _decAt > _cfgMaxDecAge ? BoundaryStatus.Stale
            : _decKind is not (DecisionKind.Accept or DecisionKind.Constrain) ? BoundaryStatus.NotPermitted
            : _records.Full ? BoundaryStatus.Full
            : BoundaryStatus.Recorded;
        // (issuer tag is hard-wired to the governor's tag in fscp_core, so Unauthorized cannot occur)

        // supervisor
        bool hbEarly = _hbSeen && hbKick && _hbCnt < _cfgHbMin;
        bool hbLate = _hbSeen && !hbKick && _hbCnt >= _cfgHbMax;
        bool jobDone = _decValid;
        bool overlap = submit && _jobOpen && !jobDone;
        bool jobMiss = _jobOpen && !jobDone && _jobCnt >= _cfgDeadline;

        // ------------------------------------------------ sequential (edge)
        // AXI
        if (wrHs) { _bValid = true; _bResp = (byte)(i.WStrb == 0xF ? 0 : 2); }
        else if (i.BReady) _bValid = false;
        if (rdHs) { _rValid = true; _rData = regRData; _rResp = 0; }
        else if (i.RReady) _rValid = false;
        if (rdHs && i.ArAddr == 0x80) _nowHiLatch = (uint)(_now >> 32);

        if (regWr) WriteRegister(i.AwAddr, i.WData);

        // ingress FIFOs
        for (int g = 0; g < NumSources; g++)
            _q[g].Clock(inPush && pushKnown && inSample.SourceId == g, inSample, pickValid && pick == g);
        if (inPush && !pushKnown) _unknownPushes = Sat(_unknownPushes);
        if (collision) _injectCollisions = Sat(_injectCollisions);
        if (pickValid) _rrPtr = pick == NumSources - 1 ? 0 : pick + 1;

        // validator registers
        if (_vStatusValid)
        {
            _lastSampleStatus = _vStatus;
            if (_vStatus != SampleStatus.Accepted) _samplesRejected = Sat(_samplesRejected);
        }
        _vStatusValid = pickValid;
        if (pickValid)
        {
            _vStatus = verdict; _vStatusSource = vIn.SourceId;
            if (verdict == SampleStatus.Accepted)
            {
                if (_hasSample[vIdx])
                {
                    if (gap != 0) { _gapPending[vIdx] = true; _missingCount[vIdx] = SatAdd(_missingCount[vIdx], gap); }
                    else _gapPending[vIdx] = false;
                }
                _hasSample[vIdx] = true; _latestSeq[vIdx] = vIn.Sequence; _latestTs[vIdx] = vIn.TimestampNs;
            }
        }

        // snapshot registers
        if (_snapValid) { _snapTaken = true; _snapshotSeq++; }
        _snapValid = snapCmd;
        if (snapCmd)
        {
            _snapCreatedAt = _now; _fabricValidity = snap.Fabric; _ingressValidity = snap.Ingress;
            _skewPresent = snap.SkewPresent; _skewNs = snap.Skew;
            for (int s = 0; s < NumSources; s++)
            {
                _srcValidity[s] = snap.V[s]; _srcReason[s] = snap.R[s]; _srcAge[s] = snap.Age[s]; _srcSeq[s] = latestSeqPre![s];
            }
        }

        // supervisor registers
        bool f0 = (_faultFlags & 1) != 0, f1 = (_faultFlags & 2) != 0;
        if (hbKick) _hbCnt = 0; else if (_hbCnt != uint.MaxValue) _hbCnt++;
        if (hbEarly) _faultFlags |= 1;
        if (hbLate) _faultFlags |= 2;
        bool hbSeenOld = _hbSeen;
        if (hbKick) _hbSeen = true;
        _supHealthy = (hbSeenOld || hbKick) && !hbEarly && !hbLate && !f0 && !f1;
        bool open = _jobOpen; uint cnt = _jobCnt;
        if (open && jobDone) { _jobOpen = false; if (cnt > _worstJob) _worstJob = cnt; }
        if (jobMiss) { _jobOpen = false; _faultFlags |= 4; _deadlineMet = false; _deadlineMisses = Sat(_deadlineMisses); }
        if (overlap) { _faultFlags |= 8; _deadlineMet = false; }
        if (submit && !(open && !jobDone && !jobMiss)) { _jobOpen = true; _jobCnt = 0; }
        else if (open && !jobDone && !jobMiss) _jobCnt = cnt + 1;

        // boundary registers (before governor registers move)
        if (_mbResultValid) _lastMbResult = _mbResult;
        _mbResultValid = _decValid;
        bool doRecord = _decValid && mbVerdict == BoundaryStatus.Recorded;
        _records.Clock(doRecord, new DecisionRecord(_decReqId, _decStateSeq, _decKind, _decReason), recPop);
        if (_decValid)
        {
            _mbResult = mbVerdict;
            if (mbVerdict == BoundaryStatus.Recorded) _mbRecorded = Sat(_mbRecorded);
            else _mbRejected = Sat(_mbRejected);
        }

        // governor registers
        _decValid = submit;
        if (submit)
        {
            _decReqId = (ushort)(_intent & 0xFFFF); _decStateSeq = snapshotSeqPre;
            _decKind = decKind; _decReason = decReason; _decAt = _now;
        }

        _now += NsPerCycle;
    }

    // ---------------------------------------------------------------- registers
    /// <summary>Combinational read mux of fscp_core (value captured into RDATA on an AR handshake).</summary>
    public uint ReadRegister(byte addr)
    {
        switch (addr)
        {
            case 0x00: return ChipId;
            case 0x1C: return _cfgMaxStateAge;
            case 0x20: return _cfgMaxDecAge;
            case 0x24: return _cfgMaxSkew;
            case 0x28: return _cfgHbMin;
            case 0x2C: return _cfgHbMax;
            case 0x30: return _cfgDeadline;
            case 0x34: return _cfgHoldDrain ? 1u : 0u;
            case 0x80: return (uint)_now;
            case 0x84: return _nowHiLatch;
            case 0x88:
                uint ovf = 0;
                for (int s = 0; s < NumSources; s++) if (_q[s].OverflowLatched) ovf |= 1u << s;
                return (uint)_ingressValidity | ((uint)_fabricValidity << 2) | (B(_snapTaken) << 4)
                    | (B(_supHealthy) << 5) | (B(_deadlineMet) << 6) | ((uint)_faultFlags << 8)
                    | (B(_records.Empty) << 12) | (B(_skewPresent) << 13) | (ovf << 16)
                    | ((uint)_lastSampleStatus << 24) | ((uint)_lastMbResult << 28);
            case 0x8C: return _decReqId | ((uint)_decKind << 16) | ((uint)_decReason << 18);
            case 0x90: return _decStateSeq;
            case 0x94: return _samplesRejected;
            case 0x98: return _unknownPushes;
            case 0x9C: return _mbRecorded;
            case 0xA0: return _mbRejected;
            case 0xA4: return _deadlineMisses;
            case 0xA8: return (uint)_skewNs;
            case 0xAC: { var r = _records.HeadOrDefault; return r.RequestId | ((uint)r.Kind << 16) | ((uint)r.Reason << 18); }
            case 0xB0: return _records.HeadOrDefault.StateSequence;
            case 0xB4: return _worstJob;
            case 0xB8: return _snapshotSeq;
            case 0xBC: return _injectCollisions;
        }
        for (int s = 0; s < NumSources; s++)
        {
            if (addr == 0x40 + 4 * s) return _cfgSrcAge[s];
            if (addr == 0xC0 + 4 * s)
                return (uint)_srcValidity[s] | ((uint)_srcReason[s] << 2) | (B(_q[s].OverflowLatched) << 5)
                    | ((uint)(_q[s].Count & 0xFF) << 8) | ((uint)(_q[s].HighWatermark & 0xFF) << 16);
            if (addr == 0xE0 + 4 * s) return _srcSeq[s];
        }
        return 0xBAD0_ADD0;
    }

    private void WriteRegister(byte addr, uint data)
    {
        switch (addr)
        {
            case 0x08: _smpSeq = data; return;
            case 0x0C: _smpTs = (_smpTs & 0xFFFF_FFFF_0000_0000) | data; return;
            case 0x10: _smpTs = (_smpTs & 0xFFFF_FFFF) | ((ulong)data << 32); return;
            case 0x14: _smpMeta = data; return;
            case 0x18: _intent = data; return;
            case 0x1C: _cfgMaxStateAge = data; return;
            case 0x20: _cfgMaxDecAge = data; return;
            case 0x24: _cfgMaxSkew = data; return;
            case 0x28: _cfgHbMin = data; return;
            case 0x2C: _cfgHbMax = data; return;
            case 0x30: _cfgDeadline = data; return;
            case 0x34: _cfgHoldDrain = (data & 1) != 0; return;
        }
        for (int s = 0; s < NumSources; s++) if (addr == 0x40 + 4 * s) _cfgSrcAge[s] = data;
    }

    // ---------------------------------------------------------------- blocks
    private SampleStatus Validate(in SensorSample s, out int idx, out uint gap)
    {
        bool known = s.SourceId < NumSources;
        idx = known ? s.SourceId : 0;
        uint prevSeq = _latestSeq[idx]; ulong prevTs = _latestTs[idx]; bool prevOk = _hasSample[idx];
        gap = unchecked(s.Sequence - prevSeq - 1);
        if (!known) return SampleStatus.UnknownSource;
        if (!s.IntegrityOk || !s.DigestPresent || s.PayloadVersion == 0) return SampleStatus.IntegrityFailure;
        if (s.TimestampNs > _now) return SampleStatus.FutureTimestamp;
        if (prevOk && s.Sequence == prevSeq) return SampleStatus.DuplicateSequence;
        if (prevOk && s.Sequence < prevSeq) return SampleStatus.OutOfOrder;
        if (prevOk && s.TimestampNs < prevTs) return SampleStatus.TimestampRegression;
        return SampleStatus.Accepted;
    }

    private readonly record struct SnapResult(
        FabricValidity Fabric, FabricValidity Ingress, bool SkewPresent, ulong Skew,
        SourceValidity[] V, ObsReason[] R, ulong[] Age);

    private SnapResult ComputeSnapshot()
    {
        var v = new SourceValidity[NumSources]; var r = new ObsReason[NumSources]; var age = new ulong[NumSources];
        ulong tsMin = ulong.MaxValue, tsMax = 0; int nValid = 0; bool anyInvalid = false, anyNotValid = false, anyGap = false, anyOvf = false;
        for (int s = 0; s < NumSources; s++)
        {
            age[s] = unchecked(_now - _latestTs[s]);
            if (!_hasSample[s]) { v[s] = SourceValidity.Missing; r[s] = ObsReason.NoAcceptedSample; age[s] = 0; }
            else if (_latestTs[s] > _now) { v[s] = SourceValidity.Invalid; r[s] = ObsReason.FutureTimestamp; }
            else if (age[s] > _cfgSrcAge[s]) { v[s] = SourceValidity.Stale; r[s] = ObsReason.SampleTooOld; }
            else
            {
                v[s] = SourceValidity.Valid; r[s] = _gapPending[s] ? ObsReason.SequenceGap : ObsReason.Fresh;
                nValid++; tsMin = Math.Min(tsMin, _latestTs[s]); tsMax = Math.Max(tsMax, _latestTs[s]);
            }
            anyInvalid |= v[s] == SourceValidity.Invalid;
            anyNotValid |= v[s] != SourceValidity.Valid;
            anyGap |= _gapPending[s] && _hasSample[s];
            anyOvf |= _q[s].OverflowLatched;
        }
        ulong skew = nValid >= 2 ? tsMax - tsMin : 0;
        bool skewBad = nValid >= 2 && skew > _cfgMaxSkew;
        FabricValidity fv;
        if (anyInvalid) fv = FabricValidity.Invalid;
        else if (anyNotValid || anyGap) fv = FabricValidity.Degraded;
        else if (skewBad)
        {
            fv = FabricValidity.Degraded;
            for (int s = 0; s < NumSources; s++) if (v[s] == SourceValidity.Valid) r[s] = ObsReason.SnapshotSkew;
        }
        else fv = FabricValidity.Valid;
        var iv = anyOvf && fv != FabricValidity.Invalid ? FabricValidity.Degraded : fv;
        return new SnapResult(fv, iv, nValid >= 2, skew, v, r, age);
    }

    private void ApplyReset()
    {
        _now = 0; _bValid = _rValid = false; _bResp = _rResp = 0; _rData = 0;
        _smpSeq = _smpMeta = _intent = 0; _smpTs = 0;
        _cfgMaxStateAge = _cfgMaxDecAge = _cfgMaxSkew = _cfgHbMin = _cfgHbMax = 0; _cfgDeadline = 4; _cfgHoldDrain = false;
        Array.Clear(_cfgSrcAge); _nowHiLatch = 0;
        foreach (var q in _q) q.Reset();
        _unknownPushes = _injectCollisions = 0; _rrPtr = 0;
        _vStatusValid = false; _vStatus = SampleStatus.UnknownSource; _vStatusSource = 0;
        Array.Clear(_hasSample); Array.Clear(_gapPending); Array.Clear(_latestSeq); Array.Clear(_missingCount); Array.Clear(_latestTs);
        _samplesRejected = 0; _lastSampleStatus = SampleStatus.UnknownSource;
        _snapValid = _skewPresent = _snapTaken = false; _snapCreatedAt = _skewNs = 0;
        _fabricValidity = _ingressValidity = FabricValidity.Invalid;
        Array.Fill(_srcValidity, SourceValidity.Missing); Array.Fill(_srcReason, ObsReason.NoAcceptedSample);
        Array.Clear(_srcAge); Array.Clear(_srcSeq); _snapshotSeq = 0;
        _hbCnt = _jobCnt = _deadlineMisses = _worstJob = 0; _hbSeen = _jobOpen = _supHealthy = false; _deadlineMet = true; _faultFlags = 0;
        _decValid = false; _decReqId = 0; _decStateSeq = 0; _decKind = DecisionKind.Reject; _decReason = ReasonCodes.SupervisorUnhealthy; _decAt = 0;
        _records.Reset(); _mbResultValid = false; _mbResult = _lastMbResult = BoundaryStatus.NotPermitted; _mbRecorded = _mbRejected = 0;
    }

    private static uint B(bool b) => b ? 1u : 0u;
    private static uint Sat(uint v) => v == uint.MaxValue ? v : v + 1;
    private static uint SatAdd(uint a, uint b) { ulong s = (ulong)a + b; return s > uint.MaxValue ? uint.MaxValue : (uint)s; }

    // Diagnostic read-only views (not part of the register map)
    public SampleStatus LastValidatorStatus => _vStatus;
    public byte LastValidatorSource => _vStatusSource;
    public uint MissingSequenceCount(int source) => _missingCount[source];
    public ulong SourceAgeNs(int source) => _srcAge[source];
}
